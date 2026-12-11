# Notebook notes and manual questions

This directory contains short command reminders and Vietnamese prompts for manual evaluation. Run commands from the repository root unless their note says to change directories. Setup and dependencies are described in the [root README](../README.md) and [setup guide](../docs/SETUP.md).

## Commands by purpose

- **Start services:** [`command/server.txt`](command/server.txt) starts Ollama when local chat is selected and starts FastAPI; [`command/client.txt`](command/client.txt) starts Next.js.
- **Prepare data:** [`command/getlink.txt`](command/getlink.txt) collects links; [`command/pipeline.txt`](command/pipeline.txt) processes raw text or crawled pages using `OPENAI_API_KEY`; [`command/upgrade_dataset.txt`](command/upgrade_dataset.txt) runs the optional OpenAI dataset upgrade with its fixed input path.
- **Build retrieval:** [`command/ingest.txt`](command/ingest.txt) builds the FAISS index for the selected embedding engine.
- **Environment:** [`command/venv.txt`](command/venv.txt) activates the Windows Python virtual environment.

Data preparation outputs do not automatically become the ingester's input. See the [data pipeline guide](../docs/DATA_PIPELINE.md) for the paths and prerequisites.

## Question sets

These are manual test inputs, not automated pass/fail tests. The Vietnamese question lines are intentionally preserved.

- [`question/top_50.txt`](question/top_50.txt): 50 prompts covering dental facts, comparisons, and requests for diagnosis or medication advice.
- [`question/all_questions.txt`](question/all_questions.txt): broader dental topics and edge cases for checking retrieval coverage and answer quality.
- [`question/off_topic_questions.txt`](question/off_topic_questions.txt): unrelated, ambiguous, and sensitive prompts for checking scope and safe responses.
