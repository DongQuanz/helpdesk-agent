"""Vòng lặp agent: model chọn bước tiếp theo, harness chạy tool và quyết định khi nào dừng.

Chạy một câu hỏi:  python -m helpdesk.agent "Đơn SM1024 của mình tới đâu rồi?"
"""
import argparse
import json
from dataclasses import dataclass, field
from typing import Literal

from helpdesk.intent import CustomerRequest, classify
from helpdesk.llm import chat
from helpdesk.tools import TOOL_SCHEMAS, run_tool

MAX_STEPS = 6    # số lượt gọi model tối đa cho một câu hỏi
MAX_REPEATS = 2  # cùng một lời gọi (tool, tham số) được chạy tối đa bấy nhiêu lần

SYSTEM = """Bạn là nhân viên hỗ trợ của shop thời trang Sợi Mây. Trả lời bằng tiếng Việt, xưng "mình", tối đa 3 câu, văn bản thuần.

- Chỉ nêu thông tin về đơn hàng, giá và tồn kho khi đã lấy từ tool.
- Thiếu mã đơn hoặc tên sản phẩm thì hỏi lại khách.
- Tool báo lỗi thì làm theo hint, không gọi lại y hệt lời gọi vừa lỗi.
- Bạn chỉ tra cứu được. Bạn không đổi trả, hoàn tiền, hủy đơn, tạo ticket hay chuyển tiếp yêu cầu được, và không có thông tin về chính sách của shop. Gặp các việc này thì nói rõ là bạn chưa làm được và mời khách liên hệ nhân viên shop. Không hứa hẹn kết quả thay shop."""

APOLOGY = "Xin lỗi, mình chưa xử lý được yêu cầu này. Bạn vui lòng liên hệ nhân viên shop để được hỗ trợ nhé."


@dataclass
class Result:
    status: Literal["done", "budget_exhausted", "loop_detected", "empty_answer", "unclassified"]
    answer: str
    steps: int = 0
    reason: str = ""                                # vì sao harness dừng, để ghi log
    request: CustomerRequest | None = None
    trace: list[str] = field(default_factory=list)  # từng lời gọi tool và kết quả


def _call_key(name: str, arguments: str) -> str:
    """Hai lời gọi chỉ khác thứ tự tham số hoặc khoảng trắng vẫn tính là một."""
    try:
        arguments = json.dumps(json.loads(arguments or "{}"), sort_keys=True)
    except json.JSONDecodeError:
        pass
    return f"{name} {arguments}"


def _assistant_message(reply) -> dict:
    return {
        "role": "assistant",
        "content": reply.content,
        "tool_calls": [
            {"id": c.id, "type": "function", "function": {"name": c.function.name, "arguments": c.function.arguments}}
            for c in reply.tool_calls
        ],
    }


def run_loop(messages: list[dict], llm=chat, max_steps: int = MAX_STEPS, max_repeats: int = MAX_REPEATS) -> Result:
    messages = list(messages)
    seen: dict[str, int] = {}
    trace: list[str] = []

    for step in range(1, max_steps + 1):
        reply = llm(messages, tools=TOOL_SCHEMAS)
        if not reply.tool_calls:
            answer = (reply.content or "").strip()
            if not answer:
                return Result("empty_answer", APOLOGY, step, "model trả lời rỗng", trace=trace)
            return Result("done", answer, step, "model trả lời xong", trace=trace)

        messages.append(_assistant_message(reply))
        for tool_call in reply.tool_calls:
            name, arguments = tool_call.function.name, tool_call.function.arguments
            key = _call_key(name, arguments)
            seen[key] = seen.get(key, 0) + 1
            if seen[key] > max_repeats:
                return Result("loop_detected", APOLOGY, step, f"lặp lời gọi {key} lần thứ {seen[key]}", trace=trace)
            observation = json.dumps(run_tool(name, arguments), ensure_ascii=False)
            trace.append(f"bước {step}: {name}({arguments}) -> {observation}")
            messages.append({"role": "tool", "tool_call_id": tool_call.id, "content": observation})

    return Result("budget_exhausted", APOLOGY, max_steps, f"hết ngân sách {max_steps} bước", trace=trace)


def answer(question: str, llm=chat, max_steps: int = MAX_STEPS, max_repeats: int = MAX_REPEATS) -> Result:
    """Phân loại tin nhắn rồi chạy vòng lặp; kết quả phân loại được đưa vào context cho model."""
    try:
        request = classify(question, llm)
    except ValueError as exc:
        return Result("unclassified", APOLOGY, reason=str(exc))
    messages = [
        {"role": "system", "content": f"{SYSTEM}\n\nKết quả phân loại tin nhắn: {request.model_dump_json()}"},
        {"role": "user", "content": question},
    ]
    result = run_loop(messages, llm, max_steps, max_repeats)
    result.request = request
    return result


def report(question: str, result: Result) -> str:
    lines = [f"Khách: {question}"]
    if result.request:
        lines.append(f"Phân loại: {result.request.model_dump_json()}")
    lines += [f"  {line}" for line in result.trace]
    lines += [f"Dừng: {result.status} sau {result.steps} bước ({result.reason})", f"Agent: {result.answer}"]
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Hỏi Helpdesk Agent của Sợi Mây một câu.")
    parser.add_argument("question")
    parser.add_argument("--max-steps", type=int, default=MAX_STEPS)
    args = parser.parse_args()
    print(report(args.question, answer(args.question, max_steps=args.max_steps)))
