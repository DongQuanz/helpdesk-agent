import json

from helpdesk.agent import answer, run_loop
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
