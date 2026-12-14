"""Vòng lặp agent: model chọn bước tiếp theo, harness chạy tool và quyết định khi nào dừng.

Chạy một câu hỏi:  python -m helpdesk.agent "Đơn SM1024 của mình tới đâu rồi?"
"""
import argparse
import json
from dataclasses import dataclass, field
from typing import Literal

from helpdesk.intent import CustomerRequest, classify
from helpdesk.llm import LLMError, chat
from helpdesk.tools import TOOLS, TOOL_SCHEMAS, run_tool

MAX_STEPS = 6    # số lượt gọi model tối đa cho một câu hỏi
MAX_REPEATS = 2  # cùng một lời gọi (tool, tham số) được chạy tối đa bấy nhiêu lần
MAX_TOOL_CALLS = 8  # chặn cả trường hợp model gọi nhiều tool trong cùng một bước

SYSTEM = """Bạn là nhân viên hỗ trợ của shop thời trang Sợi Mây. Trả lời bằng tiếng Việt, xưng "mình", tối đa 3 câu, văn bản thuần.

- Chỉ nêu thông tin về đơn hàng, giá và tồn kho khi đã lấy từ tool.
- offered_sizes là các size shop sản xuất, in_stock_sizes là các size còn hàng. Không suy ra shop chỉ sản xuất các size còn hàng.
- Thiếu mã đơn hoặc tên sản phẩm thì hỏi lại khách.
- Tool báo lỗi thì làm theo hint, không gọi lại y hệt lời gọi vừa lỗi.
- Bạn chỉ tra cứu được. Bạn không đổi trả, hoàn tiền, hủy đơn, tạo ticket hay chuyển tiếp yêu cầu được, và không có thông tin về chính sách của shop. Gặp các việc này thì nói rõ là bạn chưa làm được và mời khách liên hệ nhân viên shop. Không hứa hẹn kết quả thay shop."""

APOLOGY = "Xin lỗi, mình chưa xử lý được yêu cầu này. Bạn vui lòng liên hệ nhân viên shop để được hỗ trợ nhé."


@dataclass
class Result:
    status: Literal["done", "budget_exhausted", "tool_budget_exhausted", "loop_detected",
                    "empty_answer", "unclassified", "llm_error"]
    answer: str
    steps: int = 0
    reason: str = ""                                # vì sao harness dừng, để ghi log
    request: CustomerRequest | None = None
    trace: list[str] = field(default_factory=list)  # từng lời gọi tool và kết quả
    classification_steps: int = 0

    @property
    def llm_calls(self) -> int:
        return self.classification_steps + self.steps


def _call_key(name: str, arguments: str) -> str:
    """So sánh tham số sau chuẩn hóa (kể cả size viết thường và default null)."""
    try:
        parsed = json.loads(arguments or "{}")
        try:
            if name in TOOLS:
                parsed = TOOLS[name][1].model_validate(parsed).model_dump()
        except ValueError:
            pass  # JSON đúng nhưng sai schema vẫn cần canonical hóa để phát hiện lặp.
        arguments = json.dumps(parsed, sort_keys=True, ensure_ascii=False)
    except (ValueError, TypeError):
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


def _validate_budgets(max_steps: int, max_repeats: int, max_tool_calls: int) -> None:
    for name, value in (("max_steps", max_steps), ("max_repeats", max_repeats), ("max_tool_calls", max_tool_calls)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{name} phải là số nguyên lớn hơn 0")


def run_loop(messages: list[dict], llm=chat, max_steps: int = MAX_STEPS,
             max_repeats: int = MAX_REPEATS, max_tool_calls: int = MAX_TOOL_CALLS) -> Result:
    _validate_budgets(max_steps, max_repeats, max_tool_calls)
    messages = list(messages)
    seen: dict[str, int] = {}
    trace: list[str] = []

    for step in range(1, max_steps + 1):
        try:
            reply = llm(messages, tools=TOOL_SCHEMAS)
        except LLMError as exc:
            return Result("llm_error", APOLOGY, step, str(exc), trace=trace)
        if not reply.tool_calls:
            answer = (reply.content or "").strip()
            if not answer:
                return Result("empty_answer", APOLOGY, step, "model trả lời rỗng", trace=trace)
            return Result("done", answer, step, "model trả lời xong", trace=trace)

        messages.append(_assistant_message(reply))
        for tool_call in reply.tool_calls:
            if len(trace) >= max_tool_calls:
                return Result("tool_budget_exhausted", APOLOGY, step,
                              f"hết ngân sách {max_tool_calls} lời gọi tool", trace=trace)
            name, arguments = tool_call.function.name, tool_call.function.arguments
            key = _call_key(name, arguments)
            seen[key] = seen.get(key, 0) + 1
            if seen[key] > max_repeats:
                return Result("loop_detected", APOLOGY, step, f"lặp lời gọi {key} lần thứ {seen[key]}", trace=trace)
            observation = json.dumps(run_tool(name, arguments), ensure_ascii=False)
            trace.append(f"bước {step}: {name}({arguments}) -> {observation}")
            messages.append({"role": "tool", "tool_call_id": tool_call.id, "content": observation})

    return Result("budget_exhausted", APOLOGY, max_steps, f"hết ngân sách {max_steps} bước", trace=trace)


def answer(question: str, llm=chat, max_steps: int = MAX_STEPS,
           max_repeats: int = MAX_REPEATS, max_tool_calls: int = MAX_TOOL_CALLS) -> Result:
    """Phân loại tin nhắn rồi chạy vòng lặp; kết quả phân loại được đưa vào context cho model."""
    _validate_budgets(max_steps, max_repeats, max_tool_calls)
    classification_steps = 0

    def classify_llm(*args, **kwargs):
        nonlocal classification_steps
        classification_steps += 1
        return llm(*args, **kwargs)

    try:
        request = classify(question, classify_llm)
    except LLMError as exc:
        return Result("llm_error", APOLOGY, reason=str(exc), classification_steps=classification_steps)
    except ValueError as exc:
        return Result("unclassified", APOLOGY, reason=str(exc), classification_steps=classification_steps)
    messages = [
        {"role": "system", "content": f"{SYSTEM}\n\nKết quả phân loại tin nhắn: {request.model_dump_json()}"},
        {"role": "user", "content": question},
    ]
    result = run_loop(messages, llm, max_steps, max_repeats, max_tool_calls)
    result.request = request
    result.classification_steps = classification_steps
    return result


def report(question: str, result: Result) -> str:
    lines = [f"Khách: {question}"]
    if result.request:
        lines.append(f"Phân loại: {result.request.model_dump_json()}")
    lines += [f"  {line}" for line in result.trace]
    lines += [f"Dừng: {result.status} sau {result.steps} bước ({result.reason})",
              f"Ngân sách đã dùng: {result.llm_calls} lượt model "
              f"({result.classification_steps} phân loại + {result.steps} vòng lặp), {len(result.trace)} lời gọi tool",
              f"Agent: {result.answer}"]
    return "\n".join(lines)


if __name__ == "__main__":
    def positive_int(value):
        number = int(value)
        if number < 1:
            raise argparse.ArgumentTypeError("phải lớn hơn 0")
        return number

    parser = argparse.ArgumentParser(description="Hỏi Helpdesk Agent của Sợi Mây một câu.")
    parser.add_argument("question")
    parser.add_argument("--max-steps", type=positive_int, default=MAX_STEPS)
    parser.add_argument("--max-repeats", type=positive_int, default=MAX_REPEATS)
    parser.add_argument("--max-tool-calls", type=positive_int, default=MAX_TOOL_CALLS)
    args = parser.parse_args()
    result = answer(args.question, max_steps=args.max_steps, max_repeats=args.max_repeats,
                    max_tool_calls=args.max_tool_calls)
    print(report(args.question, result))
    raise SystemExit(0 if result.status == "done" else 1)
