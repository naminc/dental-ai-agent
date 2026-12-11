# Setup and local operation

Run commands from the repository root unless a step says otherwise. The [quick start](../README.md#quick-start) uses PowerShell.

## Configuration

1. Create a Python virtual environment and install `requirements.txt`.
2. Copy `.env.example` to `.env`. Set `DATABASE_URL` to an existing MySQL database and set a private `SECRET_KEY`. The example `sk-proj-` value is only a placeholder.
3. Choose `EMBEDDING_ENGINE=local` or `openai`. Build the matching index with `python -m src.retriever.ingest --engine local` or `--engine openai`.
4. Choose `LLM_ENGINE=local` or `openai`. For OpenAI, set `OPENAI_API_KEY` and optionally `OPENAI_CHAT_MODEL`. For local chat, start Ollama, make the model named by `OLLAMA_CHAT_MODEL` available, and check `OLLAMA_BASE_URL`.
5. Copy `frontend/nextjs-app/.env.example` to `frontend/nextjs-app/.env.local`. Set `NEXT_PUBLIC_API_URL` if the API address differs.

Other settings include `TOP_K`, `MULTI_QUERY_EXPANSION`, `ACCESS_TOKEN_EXPIRE_MINUTES`, and `LOG_FILE`. See `src/config.py` for defaults and tool code for tool specific settings. Keep credentials out of version control.

## Start and verify

Start `uvicorn api.main:app --reload --host 127.0.0.1 --port 8000` from the root. In another terminal, run `npm ci` once and `npm run dev` from `frontend/nextjs-app`. Visit `http://localhost:3000`. Check `http://127.0.0.1:8000/health`, then register or sign in and send a question to verify MySQL, the index, and the model together. `/health` returns a fixed status and does not check these dependencies.

The API creates missing SQLAlchemy tables when imported but does not migrate existing schemas. The lifespan startup logs chatbot initialization errors and may leave the API running without a working chat service.

## Production deployment

The tracked `gunicorn_conf.py` matches the working aaPanel deployment: Gunicorn runs `uvicorn.workers.UvicornWorker` as user `www`, with one worker and a loopback bind at `127.0.0.1:8001`. Its working directory and PID file are under `/www/wwwroot/dental-ai`; access and error logs are under `/www/wwwlogs/python/dental-ai/`. It sets `timeout=300`, `graceful_timeout=30`, `keepalive=75`, `max_requests=500`, and `max_requests_jitter=50`. The reverse proxy forwards API requests to port 8001.

On that server, use the project virtual environment and point aaPanel's Gunicorn command at `gunicorn_conf.py` with `api.main:app` as the application. Ensure the `www` user can write the configured PID and log paths. Adapt the absolute paths and bind for any other server. The `threads=1` setting does not add concurrency to the Uvicorn worker. OpenAI connection warmup is handled by the FastAPI lifespan in `api/lifespan.py`.

Local development on Windows uses Uvicorn with `--reload` and port 8000. To rehearse Gunicorn behavior, use Linux, WSL, or a container with local paths and ports; do not reuse the production user, PID, or log paths on your machine. Keep frontend `NEXT_PUBLIC_API_URL` aligned with the API address in each environment.

## Checks

```powershell
python -m unittest discover -s tests
cd frontend/nextjs-app
npm test
npx tsc --noEmit --incremental false
npm run lint
npm run build
```

## Common failures

- **Database connection:** check MySQL, the database name, credentials, and `DATABASE_URL` (`mysql+pymysql`).
- **Missing index:** ingest with the same engine named by `EMBEDDING_ENGINE`. Expected files are `data/vector_db/<engine>/faiss.index` and `metadata.json`.
- **Model request:** check `OPENAI_API_KEY`, or Ollama's URL and installed model.
- **Browser API request:** check `NEXT_PUBLIC_API_URL`, the backend port, and restart Next.js after changing `.env.local`.
