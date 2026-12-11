# Application architecture

## Boundaries

`frontend/nextjs-app` provides the interface. The chat hook manages state, `lib/chat-api.ts` makes HTTP calls, and `lib/stream-reader.ts` parses the stream. `api/main.py` registers FastAPI routers and creates missing SQLAlchemy tables. `src/auth` handles accounts, JWT login, and optional TOTP two factor authentication. `src/chat/router.py` handles HTTP and SSE while `src/chat/repository.py` persists conversations. `src/agent/chatbot.py` coordinates question handling and answer generation. `src/retriever` loads the index, expands queries, and scores search results. `tools/` prepares data; `data/` holds source and generated retrieval artifacts.

## Chat flow

1. The authenticated frontend sends `POST /api/chat` with `user_question`, `session_id`, and `chat_history`.
2. The router saves the user message to MySQL before opening the stream. A failed save returns an HTTP error.
3. The chatbot rewrites the question, extracts categories, optionally expands the query, retrieves context, and generates an answer.
4. The router sends UTF-8 `text/event-stream` frames with `data: ` JSON payloads: `{"token":"..."}` for text, `{"done":true,"sources":[],"rewritten_query":"..."}` after the assistant answer is saved, or `{"error":"..."}` on a stream or assistant save failure. It does not use named SSE `event:` fields.
5. The frontend displays tokens, handles error payloads, and reloads saved conversations through session and message endpoints.

If saving the answer fails, the stream sends `error` and no `done`. Earlier tokens may already have reached the browser although the answer was not stored.

## Retrieval

Ingestion embeds `title`, `section`, `summary`, and `content`. Normalized vectors go into a FAISS `IndexFlatIP` with separate `metadata.json`. The selected embedding engine must match the index directory. At query time, Vietnamese tokenization feeds BM25 and FAISS returns semantic candidates. `HybridScorer` merges ranks with reciprocal rank fusion (RRF, `k=60`), giving BM25 more weight for cost, process, and duration phrases. `Retriever` can filter by extracted disease categories and combine results across query variants. `TOP_K` limits final context items. Set `MULTI_QUERY_EXPANSION=false` to disable expansion.

## Authentication and persistence

`/api/auth` exposes registration, login, profile, password, and two factor routes. Protected chat routes use a bearer token to identify the current user. Session and message operations are scoped to that user. MySQL stores chat history; FAISS and JSON metadata are separate retrieval artifacts. SQLAlchemy `create_all` is not a migration system.

Relevant chat routes are `POST /api/chat`, `GET /api/chat/sessions`, `GET /api/chat/sessions/{session_id}/messages`, `DELETE /api/chat/sessions/{session_id}`, and `DELETE /api/chat/sessions`. See `src/auth/router.py`, `src/chat/router.py`, and their schemas for exact request and response models.
