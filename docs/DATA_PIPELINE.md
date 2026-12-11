# Data pipeline

## Source and index

The ingester reads `data/raw/dental_dataset_v2.json` if it exists, otherwise `data/raw/dental_dataset.json`. Entries have fields such as `id`, `title`, `section`, `content`, `source`, and `metadata`; v2 may add `summary`. Retrieval can use `metadata.disease` when present. Keep JSON keys and program data values unchanged.

Run from the repository root:

```powershell
python -m src.retriever.ingest --engine local
# Or, with OPENAI_API_KEY set:
python -m src.retriever.ingest --engine openai
```

Each run writes `data/vector_db/<engine>/faiss.index` and `metadata.json`, plus `data/processed/chunks.json`. Chat loads the directory selected by `EMBEDDING_ENGINE`. Rebuild after changing source data or embedding engine.

## Preparation tools

Run the commands below from the repository root. The tools' default input and output paths are anchored under `tools/`, so they also work when invoked from another directory with an absolute script path. Explicit relative `--input`, `--output`, `--raw-dir`, and `--links` paths are relative to your current directory. Sample inputs exist in `tools/raw/`, `tools/links/`, and `tools/data/main/`. Both pipeline modes and the upgrade require `OPENAI_API_KEY`.

- `python tools/get_links.py` collects links into `tools/links/test2.txt`; it refuses to replace an existing file unless `--overwrite` is given. Use `--output` for another destination.
- `python tools/auto_pipeline.py --mode raw --output tools/data/test/new_raw_dataset.json` processes `.txt` files under `tools/raw/`.
- `python tools/auto_pipeline.py --mode crawl --links tools/links/test.txt --output tools/data/test/new_crawl_dataset.json` processes the checked-in link list. The default links file is also `tools/links/test.txt`.
- `python tools/upgrade_dataset.py` reads `tools/data/main/crawl_dental_dataset.json` and writes `tools/data/main/crawl_dental_dataset_v2.json`. Use `--input` and `--output` for other files.

Pipeline and upgrade output files are resumable checkpoints: rerunning with an existing valid JSON array continues or appends to it. An invalid JSON output causes an error instead of being overwritten. Preparation tools do not automatically replace the ingester input at `data/raw/dental_dataset_v2.json`. Check the output and copy it deliberately when ready. See the [notebook command notes](../notebooks/README.md).
