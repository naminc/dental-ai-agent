"""HTTP chat flow with a real SQL database and a deterministic LLM stub.

SQLite keeps this test runnable without the external MySQL and LLM services.
"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.auth.router import router as auth_router
from src.chat.dependencies import get_chatbot
from src.chat.repository import save_message_in_new_session
from src.chat.router import router as chat_router
from src.database.database import get_db
from src.database.models import Base, Message


class FakeChatbot:
    def answer_stream(self, **kwargs):
        yield "Câu trả lời thử nghiệm"
        yield {"sources": [], "rewritten_query": kwargs["user_question"]}


def events(response):
    return [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]


class ChatHttpFlowTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        db_path = Path(self.temp_dir.name) / "chat.db"
        self.engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine)

        def test_db():
            db = self.session_factory()
            try:
                yield db
            finally:
                db.close()

        self.app = FastAPI()
        self.app.include_router(auth_router)
        self.app.include_router(chat_router)
        self.app.dependency_overrides[get_db] = test_db
        self.app.dependency_overrides[get_chatbot] = lambda: FakeChatbot()
        self.session_patch = patch("src.chat.repository.SessionLocal", self.session_factory)
        self.session_patch.start()
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        self.session_patch.stop()
        self.engine.dispose()
        self.temp_dir.cleanup()

    def test_login_stream_reload_and_failed_assistant_save(self):
        registered = self.client.post("/api/auth/register", json={
            "full_name": "Test User",
            "email": "test@example.com",
            "password": "test-password-123",
            "confirm_password": "test-password-123",
        })
        self.assertEqual(registered.status_code, 201)
        login = self.client.post("/api/auth/login", json={
            "email": "test@example.com", "password": "test-password-123",
        })
        self.assertEqual(login.status_code, 200)
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        response = self.client.post("/api/chat", headers=headers, json={
            "session_id": "session-success", "user_question": "Sâu răng là gì?", "chat_history": [],
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(any(event.get("done") for event in events(response)))

        # A new HTTP request stands in for loading the session after a page refresh.
        sessions = self.client.get("/api/chat/sessions", headers=headers)
        self.assertEqual(sessions.status_code, 200)
        self.assertTrue(any(session["id"] == "session-success" for session in sessions.json()))
        messages = self.client.get("/api/chat/sessions/session-success/messages", headers=headers)
        self.assertEqual(messages.status_code, 200)
        self.assertEqual([item["role"] for item in messages.json()], ["user", "assistant"])

        def fail_assistant(*args, **kwargs):
            if args[2] == "assistant":
                raise RuntimeError("database unavailable")
            return save_message_in_new_session(*args, **kwargs)

        with patch("src.chat.router.repository.save_message_in_new_session", side_effect=fail_assistant):
            failed = self.client.post("/api/chat", headers=headers, json={
                "session_id": "session-failed", "user_question": "Viêm nướu là gì?", "chat_history": [],
            })
        failed_events = events(failed)
        self.assertTrue(any(event.get("error") for event in failed_events))
        self.assertFalse(any(event.get("done") for event in failed_events))
        with self.session_factory() as db:
            saved = db.query(Message).filter(Message.session_id == "session-failed").all()
            self.assertEqual([message.role for message in saved], ["user"])


if __name__ == "__main__":
    unittest.main()
