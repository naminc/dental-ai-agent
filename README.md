# Dental AI Agent

A Vietnamese dental question answering app with a Next.js frontend and FastAPI backend. It retrieves dental content with FAISS and BM25, streams answers from OpenAI or a local Ollama model, and stores conversations in MySQL. Accounts support optional TOTP two factor authentication.

## Requirements

- Python 3.10+, Node.js and npm compatible with Next.js 16.
- MySQL with a database accessible through `DATABASE_URL`.
- `OPENAI_API_KEY` for OpenAI chat or embeddings; Ollama and its configured model for local chat. Local embeddings use `sentence-transformers`.

## Quick start

Run from the repository root in PowerShell. Set a private `SECRET_KEY`, a working `DATABASE_URL`, and the model settings in `.env`.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
Copy-Item frontend/nextjs-app/.env.example frontend/nextjs-app/.env.local
```

Create the MySQL database named by `DATABASE_URL`. Build the index for the `EMBEDDING_ENGINE` selected in `.env`. Ingestion reads `data/raw/dental_dataset_v2.json` when available, otherwise `data/raw/dental_dataset.json`.

```powershell
python -m src.retriever.ingest --engine local
# Or: python -m src.retriever.ingest --engine openai
```

Start backend and frontend in separate terminals:

```powershell
uvicorn api.main:app --reload --host 127.0.0.1 --port 8000
```

```powershell
cd frontend/nextjs-app
npm ci
npm run dev
```

Open `http://localhost:3000`. The API health endpoint is `http://127.0.0.1:8000/health`, and interactive API docs are at `http://127.0.0.1:8000/docs`. Startup creates missing tables but does not migrate existing tables.

## Checks

From the repository root:

```powershell
python -m unittest discover -s tests
cd frontend/nextjs-app
npm test
npx tsc --noEmit --incremental false
npm run lint
npm run build
```

Live chat checks also require MySQL, an index for the selected embedding engine, and the selected LLM service.

## Guides

- [Setup and troubleshooting](docs/SETUP.md)
- [Architecture and API](docs/ARCHITECTURE.md)
- [Data pipeline](docs/DATA_PIPELINE.md)
- [Answer safety and limitations](docs/SAFETY.md)
- [Notebook notes and question sets](notebooks/README.md)
