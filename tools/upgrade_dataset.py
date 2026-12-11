"""
upgrade_dataset.py

Nâng cấp dental_dataset.json → dental_dataset_v2.json
  - Chuyển content sang Markdown (dùng - cho danh sách)
  - Tạo 1 câu summary cực ngắn cho mỗi bài
  - Tự động lưu tạm sau mỗi 50 bài để tránh mất dữ liệu

Run from the repository root: python tools/upgrade_dataset.py
"""

import json
import os
import time
import argparse
import tempfile
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI, APIError, APITimeoutError, RateLimitError
from tqdm import tqdm

load_dotenv()

# Cấu hình
# Input path
TOOLS_DIR = Path(__file__).resolve().parent
INPUT_PATH = TOOLS_DIR / "data/main/crawl_dental_dataset.json"
OUTPUT_PATH = TOOLS_DIR / "data/main/crawl_dental_dataset_v2.json"
# Checkpoint interval
CHECKPOINT_INTERVAL = 50

# OpenAI client
def _openai_client():
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        raise ValueError("OPENAI_API_KEY is required for dataset upgrade")
    return OpenAI(api_key=key)
# System prompt

SYSTEM_PROMPT = """\
Bạn là trợ lý chuyên xử lý dữ liệu nha khoa. Nhiệm vụ:

1. **Chuyển nội dung sang Markdown**:
   - Dùng `- ` cho danh sách (KHÔNG dùng số thứ tự).
   - Dùng `**in đậm**` cho thuật ngữ y khoa quan trọng.
   - Giữ nguyên tất cả thông tin gốc, KHÔNG thêm bớt nội dung.
   - Tách đoạn hợp lý bằng dòng trống.

2. **Viết 1 câu summary** (tóm tắt) cực ngắn (tối đa 30 từ tiếng Việt) nắm bắt ý chính của bài.

Trả về JSON hợp lệ với đúng 2 trường:
{"summary": "...", "content_md": "..."}

KHÔNG trả về bất kỳ text nào ngoài JSON."""


# Hàm gọi OpenAI API
def call_openai(title: str, section: str, content: str, max_retries: int = 5, client=None) -> dict:
    """Gọi OpenAI API với retry logic khi gặp lỗi mạng/rate-limit."""
    # User message
    user_msg = (
        f"Tiêu đề: {title}\n"
        f"Mục: {section}\n"
        f"Nội dung:\n{content}"
    )

    client = client or _openai_client()
    # Retry logic
    for attempt in range(1, max_retries + 1):
        try:
            # Gọi OpenAI API
            resp = client.chat.completions.create(
                model=os.getenv("UPGRADE_DATASET_MODEL", "gpt-4o-mini"),
                temperature=0.2,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_msg},
                ],
            )
            # Lấy kết quả
            raw = resp.choices[0].message.content
            result = json.loads(raw)

            # Kiểm tra kết quả
            if "summary" not in result or "content_md" not in result:
                raise ValueError(f"Missing keys in response: {list(result.keys())}")

            # Trả về kết quả
            return result

        except (APITimeoutError, APIError, RateLimitError) as e:
            # Wait and retry
            wait = min(2 ** attempt, 60)
            print(f"\n  [Retry {attempt}/{max_retries}] {type(e).__name__}: {e}")
            print(f"  Đợi {wait}s rồi thử lại...")
            time.sleep(wait)

        except (json.JSONDecodeError, ValueError) as e:
            # Wait and retry
            wait = 2
            print(f"\n  [Retry {attempt}/{max_retries}] Parse error: {e}")
            time.sleep(wait)

    # Skip
    print(f"  SKIP: Không thể xử lý sau {max_retries} lần thử.")
    return None


# Hàm load kết quả đã xử lý trước đó (nếu có) để resume
def load_existing_progress(output_path: Path) -> list[dict]:
    """Load kết quả đã xử lý trước đó (nếu có) để resume."""
    if output_path.exists():
        with open(output_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if not isinstance(data, list):
                raise ValueError(f"Expected a JSON array in {output_path}")
            return data
    return []


def save_checkpoint(data: list[dict], path: Path) -> None:
    # Tạo thư mục nếu không tồn tại
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as f:
        temporary = Path(f.name)
        try:
            json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            f.close()
            temporary.unlink()
            raise
    try:
        temporary.replace(path)
    except Exception:
        temporary.unlink()
        raise


# Hàm chính
def main():
    parser = argparse.ArgumentParser(description="Upgrade a dental dataset with OpenAI")
    parser.add_argument("--input", type=Path, default=INPUT_PATH)
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    args = parser.parse_args()
    if not args.input.is_file():
        parser.error(f"Input file not found: {args.input}")
    if not os.getenv("OPENAI_API_KEY"):
        parser.error("OPENAI_API_KEY is required for dataset upgrade")
    input_path, output_path = args.input, args.output
    # Kiểm tra input path
    if input_path.resolve() == output_path.resolve():
        parser.error("Input and output paths must differ")

    # Load dataset
    with open(input_path, "r", encoding="utf-8") as f:
        dataset = json.load(f)

    # Tổng số bài viết
    total = len(dataset)
    print(f"Loaded {total} tài liệu từ {input_path}")

    # Load kết quả đã xử lý trước đó (nếu có) để resume
    results = load_existing_progress(output_path)
    processed_ids = {item["id"] for item in results}

    if results:
        print(f"Resume: đã có {len(results)} tài liệu từ lần chạy trước, tiếp tục...")

    skipped = 0
    pbar = tqdm(dataset, desc="Upgrading", unit="tài liệu")

    client = _openai_client()
    try:
        for doc in pbar:
            doc_id = doc.get("id", "")

            if doc_id in processed_ids:
                pbar.set_postfix(status="skip (đã có)")
                continue

            title = doc.get("title", "")
            section = doc.get("section", "")
            content = doc.get("content", "")

            result = call_openai(title, section, content, client=client)

            if result is None:
                skipped += 1
                upgraded = {
                    "id": doc_id,
                    "title": title,
                    "section": section,
                    "summary": "",
                    "content": content,
                    "source": doc.get("source", ""),
                    "source_name": doc.get("source_name", ""),
                    "metadata": doc.get("metadata", {}),
                }
            else:
                upgraded = {
                    "id": doc_id,
                    "title": title,
                    "section": section,
                    "summary": result["summary"],
                    "content": result["content_md"],
                    "source": doc.get("source", ""),
                    "source_name": doc.get("source_name", ""),
                    "metadata": doc.get("metadata", {}),
                }

            results.append(upgraded)
            processed_ids.add(doc_id)

            if len(results) % CHECKPOINT_INTERVAL == 0:
                save_checkpoint(results, output_path)
                pbar.set_postfix(saved=f"{len(results)}/{total}")

        save_checkpoint(results, output_path)
    finally:
        client.close()

    print(f"\n{'=' * 60}")
    print(f"  HOÀN TẤT!")
    print(f"  Tổng: {len(results)} tài liệu  |  Bỏ qua (lỗi): {skipped}")
    print(f"  Output: {output_path}")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
