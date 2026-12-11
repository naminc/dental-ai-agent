import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.chat import repository
from src.chat.router import chat
from src.chat.schemas import ChatRequest
from src.database.models import Base, ChatSession, Message, User
from src.retriever.hybrid_scoring import HybridScorer
from src.retriever.query_expansion import QueryExpander
from src.retriever.search import Retriever


class FakeIndex:
    ntotal = 3

    def search(self, vector, count):
        return np.array([[0.9, 0.8, 0.7]]), np.array([[0, 1, 2]])


class FakeBM25:
    def get_scores(self, tokens):
        return np.array([0.0, 2.0, 1.0])


class FakeEmbedder:
    def embed_query(self, query):
        return np.array([1.0, 0.0])


class HybridScoringTests(unittest.TestCase):
    def test_filtered_rrf_combines_faiss_and_bm25(self):
        scorer = HybridScorer(FakeIndex(), FakeBM25(), FakeEmbedder(), str.split)
        scores = scorer.score("niềng răng", 2, {1, 2}, 0.5, 0.5)
        self.assertEqual(set(scores), {1, 2})
        self.assertGreater(scores[1], scores[2])
        self.assertEqual(scorer.weights_for("bảng giá niềng răng"), (0.3, 0.7))

    def test_retriever_merges_scores_from_expanded_queries(self):
        retriever = Retriever.__new__(Retriever)
        retriever.metadata = [
            {"title": "Chi tiết", "section": "Điều trị"},
            {"title": "Tổng quan", "section": "Giới thiệu"},
        ]
        retriever._scorer = Mock()
        retriever._scorer.weights_for.return_value = (0.5, 0.5)
        retriever._scorer.score.side_effect = [{0: 0.8}, {1: 0.9}]
        retriever._expander = Mock()
        retriever._expander.expand.return_value = ["question", "variant"]
        result = retriever.search("question", top_k=2)
        self.assertEqual([item["title"] for item in result], ["Tổng quan", "Chi tiết"])
        self.assertEqual(retriever._scorer.score.call_count, 2)

    def test_query_expansion_falls_back_when_client_fails(self):
        expander = QueryExpander.__new__(QueryExpander)
        expander.client = Mock()
        expander.client.chat.completions.create.side_effect = RuntimeError("LLM unavailable")
        expander.model = "test"
        self.assertEqual(expander.expand("question"), ["question"])


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine)()
        self.db.add_all([
            User(id=1, full_name="A", email="a@example.com", hashed_password="x"),
            User(id=2, full_name="B", email="b@example.com", hashed_password="x"),
        ])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_save_and_read_messages_preserve_response_shape(self):
        repository.save_message(self.db, "session-1", 1, "user", "Question")
        repository.save_message(self.db, "session-1", 1, "assistant", "Answer", [{"title": "Source"}])
        self.assertEqual(len(repository.list_sessions(self.db, 1)), 1)
        self.assertEqual(repository.list_messages(self.db, "session-1", 1), [
            {"role": "user", "content": "Question", "sources": None},
            {"role": "assistant", "content": "Answer", "sources": [{"title": "Source"}]},
        ])
        self.assertIsNone(repository.list_messages(self.db, "session-1", 2))

    def test_failed_save_rolls_back_and_propagates(self):
        repository.save_message(self.db, "session-1", 1, "user", "Question")
        with self.assertRaises(PermissionError):
            repository.save_message(self.db, "session-1", 2, "assistant", "Wrong owner")
        self.assertEqual(self.db.query(Message).count(), 1)
        self.assertEqual(self.db.query(ChatSession).count(), 1)


class ChatStreamTests(unittest.IsolatedAsyncioTestCase):
    async def test_failed_assistant_save_emits_error_without_done(self):
        def save(session_id, user_id, role, content, *args):
            if role == "assistant":
                raise RuntimeError("database unavailable")

        class Bot:
            def answer_stream(self, **kwargs):
                yield "Answer"
                yield {"sources": [], "rewritten_query": "Question"}

        with patch("src.chat.router.repository.save_message_in_new_session", side_effect=save):
            response = await chat(
                ChatRequest(session_id="session-1", user_question="Question"),
                current_user=SimpleNamespace(id=1), chatbot=Bot(),
            )
            chunks = [chunk async for chunk in response.body_iterator]
        events = [json.loads(chunk.decode().removeprefix("data: ")) for chunk in chunks]
        self.assertEqual(events[0], {"token": "Answer"})
        self.assertIn("error", events[-1])
        self.assertFalse(any(event.get("done") for event in events))

    async def test_failed_user_save_returns_http_error(self):
        with patch("src.chat.router.repository.save_message_in_new_session", side_effect=RuntimeError("db")):
            with self.assertRaises(HTTPException) as caught:
                await chat(
                    ChatRequest(session_id="session-1", user_question="Question"),
                    current_user=SimpleNamespace(id=1), chatbot=object(),
                )
        self.assertEqual(caught.exception.status_code, 503)


if __name__ == "__main__":
    unittest.main()
