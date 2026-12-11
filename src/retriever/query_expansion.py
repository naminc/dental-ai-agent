"""Generate alternate search queries with the configured chat model."""

from openai import OpenAI

from src.config import (
    LLM_ENGINE, OPENAI_API_KEY, OPENAI_CHAT_MODEL,
    OLLAMA_BASE_URL, OLLAMA_CHAT_MODEL,
)
from src.lib.constants import EXPAND_QUERY_SYSTEM_PROMPT


class QueryExpander:
    def __init__(self, llm_engine: str = LLM_ENGINE) -> None:
        try:
            if llm_engine == "openai":
                self.client = OpenAI(api_key=OPENAI_API_KEY)
                self.model = OPENAI_CHAT_MODEL
            else:
                self.client = OpenAI(base_url=OLLAMA_BASE_URL, api_key="ollama")
                self.model = OLLAMA_CHAT_MODEL
        except Exception:
            self.client = None
            self.model = None

    def expand(self, query: str) -> list[str]:
        if not self.client:
            return [query]
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": EXPAND_QUERY_SYSTEM_PROMPT},
                    {"role": "user", "content": query},
                ],
                temperature=0.5,
                max_tokens=200,
            )
            raw = response.choices[0].message.content.strip()
            variants = [line.strip().lstrip("- ").strip() for line in raw.splitlines() if line.strip()]
            return [query] + [variant for variant in variants[:2] if variant]
        except Exception:
            return [query]
