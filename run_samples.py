"""Chạy 3 câu hỏi mẫu với model thật và lưu output vào runs/buoi1.txt."""
from pathlib import Path

from helpdesk.agent import answer, report

QUESTIONS = [
    "Đơn SM1024 của mình tới đâu rồi? SĐT của mình là 0901 234 567.",  # tra đơn hàng
    "Váy maxi linen có size XL không shop?",                           # tra tồn kho
    "Áo đơn SM1031 bị rách, mình muốn hoàn tiền.",                     # việc agent chưa được phép làm
]
OUTPUT = Path(__file__).parent / "runs" / "buoi1.txt"

if __name__ == "__main__":
    text = "\n\n".join(f"=== Câu {i} ===\n{report(q, answer(q))}" for i, q in enumerate(QUESTIONS, 1)) + "\n"
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(text, encoding="utf-8")
    print(text)
