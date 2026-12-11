"""FAISS, BM25 and reciprocal rank fusion for one search query."""

import logging
import time
from collections.abc import Callable

import faiss
import numpy as np
from rank_bm25 import BM25Okapi

from src.retriever.engines import EmbeddingEngine

logger = logging.getLogger(__name__)


class HybridScorer:
    RRF_K = 60
    RRF_MISS_RANK = 1000
    KEYWORD_HEAVY_SIGNALS = (
        "chi phí", "bảng giá", "giá bao nhiêu", "bao nhiêu tiền",
        "giá cả", "giá tiền", "phí", "quy trình", "các bước",
        "trình tự", "thứ tự", "mất bao lâu", "thời gian",
    )

    def __init__(
        self,
        index: faiss.Index,
        bm25: BM25Okapi,
        embedder: EmbeddingEngine,
        tokenize: Callable[[str], list[str]],
    ) -> None:
        self.index = index
        self.bm25 = bm25
        self.embedder = embedder
        self.tokenize = tokenize

    @classmethod
    def weights_for(cls, query: str) -> tuple[float, float]:
        if any(signal in query.lower() for signal in cls.KEYWORD_HEAVY_SIGNALS):
            return 0.3, 0.7
        return 0.5, 0.5

    def score(
        self,
        query: str,
        top_k: int,
        valid_indices: set[int] | None,
        w_vector: float,
        w_bm25: float,
        query_label: str = "",
    ) -> dict[int, float]:
        tag = f" [{query_label}]" if query_label else ""

        start = time.perf_counter()
        query_vector = np.array([self.embedder.embed_query(query)], dtype="float32")
        logger.info("[TIME-LOG]   Embedding%s mất: %.3fs", tag, time.perf_counter() - start)

        start = time.perf_counter()
        n_search = min(top_k * 5, self.index.ntotal)
        _, faiss_indices = self.index.search(query_vector, n_search)
        logger.info("[TIME-LOG]   FAISS Search%s mất: %.3fs", tag, time.perf_counter() - start)
        vector_ranked = [
            int(idx) for idx in faiss_indices[0]
            if idx != -1 and (valid_indices is None or int(idx) in valid_indices)
        ]

        start = time.perf_counter()
        bm25_scores = self.bm25.get_scores(self.tokenize(query))
        bm25_sorted = np.argsort(bm25_scores)[::-1]
        logger.info("[TIME-LOG]   BM25 Search%s mất: %.3fs", tag, time.perf_counter() - start)
        bm25_ranked: list[int] = []
        for idx in bm25_sorted:
            idx = int(idx)
            if bm25_scores[idx] <= 0:
                break
            if valid_indices is not None and idx not in valid_indices:
                continue
            bm25_ranked.append(idx)
            if len(bm25_ranked) >= top_k * 5:
                break

        vector_ranks = {idx: rank for rank, idx in enumerate(vector_ranked)}
        bm25_ranks = {idx: rank for rank, idx in enumerate(bm25_ranked)}
        return {
            idx: (
                w_vector / (self.RRF_K + vector_ranks.get(idx, self.RRF_MISS_RANK) + 1)
                + w_bm25 / (self.RRF_K + bm25_ranks.get(idx, self.RRF_MISS_RANK) + 1)
            )
            for idx in set(vector_ranked) | set(bm25_ranked)
        }
