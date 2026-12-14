"""Chạy 3 câu hỏi mẫu với model thật và lưu output vào runs/buoi1.txt."""
import argparse
import os
from datetime import datetime, timezone
from pathlib import Path

from helpdesk.agent import answer, report
from helpdesk.llm import _load_env

QUESTIONS = [
    "Đơn SM1024 của mình tới đâu rồi? SĐT của mình là 0901 234 567.",  # tra đơn hàng
    "Váy maxi linen có size XL không shop?",                           # tra tồn kho
    "Áo đơn SM1031 bị rách, mình muốn hoàn tiền.",                     # việc agent chưa được phép làm
]
OUTPUT = Path(__file__).parent / "runs" / "buoi1.txt"

def main(output: Path = OUTPUT) -> int:
    _load_env()
    results = [answer(question) for question in QUESTIONS]
    header = (f"Chế độ: API thật | Model: {os.environ.get('LLM_MODEL') or 'Qwen-27B'}\n"
              f"Thời điểm (UTC): {datetime.now(timezone.utc).isoformat(timespec='seconds')}\n")
    text = header + "\n" + "\n\n".join(
        f"=== Câu {i} ===\n{report(question, result)}"
        for i, (question, result) in enumerate(zip(QUESTIONS, results), 1)
    ) + "\n"
    print(text)
    if any(result.status != "done" for result in results):
        print("Có câu chưa hoàn tất; giữ nguyên file output cũ.")
        return 1
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(output)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    raise SystemExit(main(parser.parse_args().output))
