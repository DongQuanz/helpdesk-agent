import json

import pytest
from pydantic import ValidationError

from helpdesk.intent import CustomerRequest, classify
from tests.fakes import ScriptedLLM, say


def reply(**fields):
    return say(json.dumps({"intent": "order_status", "order_id": None, "phone": None, **fields}))


@pytest.mark.parametrize("raw", ["0901234567", "0901 234 567", "0901.234.567", "+84901234567", "84901234567"])
def test_phone_is_normalized(raw):
    assert CustomerRequest(intent="other", order_id=None, phone=raw).phone == "0901234567"


@pytest.mark.parametrize("raw", ["SM1024", "sm1024", "SM-1024", "#sm 1024"])
def test_order_id_is_normalized(raw):
    assert CustomerRequest(intent="other", order_id=raw, phone=None).order_id == "SM1024"


@pytest.mark.parametrize("bad", [{"intent": "refund"}, {"order_id": "1024"}, {"phone": "12345"}, {"note": "x"}])
def test_schema_rejects_bad_values(bad):
    with pytest.raises(ValidationError):
        CustomerRequest(**{"intent": "other", "order_id": None, "phone": None, **bad})


def test_missing_field_is_rejected():
    with pytest.raises(ValidationError):
        CustomerRequest.model_validate({"intent": "other"})


def test_classify_retries_with_the_error():
    llm = ScriptedLLM(say("Dạ đây ạ: order_status"), reply(order_id="SM1024"))
    assert classify("Đơn sm1024 tới đâu rồi?", llm).order_id == "SM1024"
    assert "chưa hợp lệ" in llm.requests[1][-1]["content"]


@pytest.mark.parametrize("invented", [{"order_id": "SM9999"}, {"phone": "0900000000"}])
def test_classify_rejects_values_not_in_the_message(invented):
    with pytest.raises(ValueError, match="không có trong tin nhắn"):
        classify("Đơn của mình tới đâu rồi?", ScriptedLLM(reply(**invented)))


@pytest.mark.parametrize("message, fields", [
    ("Số tham chiếu 1024", {"order_id": "SM1024"}),
    ("Đơn XSM1024 hoặc SM10245", {"order_id": "SM1024"}),
    ("SĐT 0901234567", {"order_id": "SM4567"}),
    ("Mã tham chiếu 1901234567", {"phone": "0901234567"}),
    ("SĐT 00901234567", {"phone": "0901234567"}),
])
def test_rejects_identifiers_embedded_in_other_values(message, fields):
    with pytest.raises(ValueError, match="không có trong tin nhắn"):
        classify(message, ScriptedLLM(reply(**fields)))


@pytest.mark.parametrize("message", [
    "Đơn #sm-1024, SĐT +84 (901) 234-567.",
    "SM 1024 / 0901.234.567",
])
def test_grounding_accepts_complete_formatted_identifiers(message):
    result = classify(message, ScriptedLLM(reply(order_id="SM1024", phone="0901234567")))
    assert result.order_id == "SM1024" and result.phone == "0901234567"
