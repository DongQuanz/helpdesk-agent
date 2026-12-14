import json

import pytest

from helpdesk.agent import answer, run_loop
from helpdesk.llm import LLMError
from tests.fakes import ScriptedLLM, call, say

USER = [{"role": "user", "content": "Đơn SM1024 tới đâu rồi?"}]


def test_runs_the_tool_then_answers():
    llm = ScriptedLLM(call("get_order", {"order_id": "SM1024"}), say("Đơn đang giao."))
    result = run_loop(USER, llm)
    assert (result.status, result.steps, result.answer) == ("done", 2, "Đơn đang giao.")
    observation = json.loads(llm.requests[1][-1]["content"])
    assert observation["status"] == "shipping"


def test_stops_on_the_third_identical_call():
    result = run_loop(USER, ScriptedLLM(call("get_order", {"order_id": "SM9999"})), max_steps=8)
    assert (result.status, result.steps, len(result.trace)) == ("loop_detected", 3, 2)


def test_argument_order_and_spacing_do_not_hide_a_loop():
    llm = ScriptedLLM(
        call("check_stock", '{"product": "váy", "size": "S"}'),
        call("check_stock", '{"size":"S","product":"váy"}'),
        call("check_stock", '{ "product":"váy",  "size":"S" }'),
    )
    assert run_loop(USER, llm).status == "loop_detected"


def test_invalid_arguments_are_also_canonicalized_for_loop_detection():
    llm = ScriptedLLM(
        call("get_order", '{"order_id":"SM1024", "extra":true}'),
        call("get_order", '{"extra": true, "order_id": "SM1024"}'),
    )
    assert run_loop(USER, llm, max_repeats=1).status == "loop_detected"


def test_different_calls_end_at_the_step_budget():
    calls = [call("get_order", {"order_id": f"SM{i:04d}"}) for i in range(10)]
    llm = ScriptedLLM(*calls)
    result = run_loop(USER, llm, max_steps=4)
    assert (result.status, result.steps, len(llm.requests)) == ("budget_exhausted", 4, 4)


def test_bad_tool_call_is_reported_back_to_the_model():
    llm = ScriptedLLM(call("refund_order", "{hỏng"), say("Mình chưa hoàn tiền được."))
    assert run_loop(USER, llm).status == "done"
    assert "Không có tool refund_order" in llm.requests[1][-1]["content"]


def test_empty_answer_is_not_reported_as_done():
    assert run_loop(USER, ScriptedLLM(say("  "))).status == "empty_answer"


def test_unclassifiable_message_goes_to_a_human():
    result = answer("...", ScriptedLLM(say("không phải json")))
    assert result.status == "unclassified" and "nhân viên" in result.answer


def test_parallel_calls_cannot_bypass_tool_budget(monkeypatch):
    reply = call("get_order", {"order_id": "SM1024"})
    reply.tool_calls += call("get_order", {"order_id": "SM1031"}, "c2").tool_calls
    reply.tool_calls += call("get_order", {"order_id": "SM1047"}, "c3").tool_calls
    executed = []
    monkeypatch.setattr("helpdesk.agent.run_tool", lambda name, args: executed.append(args) or {})
    llm = ScriptedLLM(reply)
    result = run_loop(USER, llm, max_tool_calls=2)
    assert result.status == "tool_budget_exhausted"
    assert len(executed) == len(result.trace) == 2
    assert len(llm.requests) == 1


def test_every_parallel_tool_result_uses_the_matching_id():
    reply = call("get_order", {"order_id": "SM1024"}, "order")
    reply.tool_calls += call("check_stock", {"product": "váy"}, "stock").tool_calls
    llm = ScriptedLLM(reply, say("Đã tra xong."))
    assert run_loop(USER, llm).status == "done"
    results = [message for message in llm.requests[1] if message["role"] == "tool"]
    assert [message["tool_call_id"] for message in results] == ["order", "stock"]


@pytest.mark.parametrize("arguments", [
    [{"product": "váy"}, {"product": "váy", "size": None}],
    [{"product": "váy", "size": "m"}, {"product": "váy", "size": "M"}],
])
def test_normalized_calls_cannot_bypass_loop_detection(arguments):
    llm = ScriptedLLM(*(call("check_stock", args) for args in arguments))
    result = run_loop(USER, llm, max_repeats=1)
    assert result.status == "loop_detected" and len(result.trace) == 1


@pytest.mark.parametrize("kwargs", [
    {"max_steps": 0}, {"max_steps": -1}, {"max_steps": True},
    {"max_repeats": 0}, {"max_tool_calls": 0},
])
def test_invalid_budgets_fail_before_calling_the_model(kwargs):
    llm = ScriptedLLM(say("x"))
    with pytest.raises(ValueError, match="lớn hơn 0"):
        answer("Xin chào", llm, **kwargs)
    assert not llm.requests


def test_classification_retry_is_counted_in_total_model_calls():
    llm = ScriptedLLM(say("json hỏng"), say('{"intent":"other","order_id":null,"phone":null}'), say("Chào bạn!"))
    result = answer("Xin chào", llm)
    assert result.status == "done"
    assert result.classification_steps == 2 and result.llm_calls == len(llm.requests) == 3


def test_api_failure_during_classification_returns_a_result():
    def unavailable(*args, **kwargs):
        raise LLMError("Lỗi API (HTTP 429). Thử lại sau.")

    result = answer("Xin chào", unavailable)
    assert result.status == "llm_error" and result.llm_calls == 1
    assert "nhân viên" in result.answer


def test_api_failure_after_a_tool_preserves_the_trace():
    llm = ScriptedLLM(call("get_order", {"order_id": "SM1024"}))

    def fail_after_tool(messages, **kwargs):
        if any(message["role"] == "tool" for message in messages):
            raise LLMError("Lỗi API (kết nối hoặc timeout).")
        return llm(messages, **kwargs)

    result = run_loop(USER, fail_after_tool)
    assert result.status == "llm_error" and result.steps == 2 and len(result.trace) == 1
