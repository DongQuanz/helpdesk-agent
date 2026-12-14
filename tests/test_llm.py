"""Kiểm tra ranh giới API bằng client giả; không gửi request ra mạng."""
from types import SimpleNamespace

import openai
import pytest

from helpdesk import llm


@pytest.fixture
def config(monkeypatch):
    monkeypatch.setattr(llm, "_load_env", lambda: None)
    monkeypatch.setenv("LLM_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("FITAI_API_KEY", "test-secret-never-log")
    monkeypatch.delenv("LLM_MODEL", raising=False)


def test_missing_config_is_a_recoverable_error(config, monkeypatch):
    monkeypatch.delenv("FITAI_API_KEY")
    with pytest.raises(llm.LLMError, match="Thiếu cấu hình FITAI_API_KEY"):
        llm.chat([])


def fake_client(monkeypatch, create):
    options = {}

    class Client:
        def __init__(self, **kwargs):
            options.update(kwargs)
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=create))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            options["closed"] = True

    monkeypatch.setattr(openai, "OpenAI", Client)
    return options


def test_transport_has_no_hidden_retries_and_caps_output(config, monkeypatch):
    sent = {}

    def create(**kwargs):
        sent.update(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message="reply")])

    options = fake_client(monkeypatch, create)
    assert llm.chat([], json_schema={"type": "object"}) == "reply"
    assert options["max_retries"] == 0 and options["timeout"] == 60 and options["closed"]
    assert sent["max_tokens"] == 1000 and sent["model"] == "Qwen-27B"
    assert sent["response_format"]["json_schema"]["strict"]


def test_connection_error_does_not_expose_server_details(config, monkeypatch):
    def create(**kwargs):
        with openai.DefaultHttpxClient() as transport:
            request = transport.build_request("POST", "https://example.invalid/v1")
        raise openai.APIConnectionError(message="test-secret-never-log", request=request)

    fake_client(monkeypatch, create)
    with pytest.raises(llm.LLMError) as error:
        llm.chat([])
    assert "kết nối hoặc timeout" in str(error.value)
    assert "test-secret-never-log" not in str(error.value)


def test_empty_choices_are_reported(config, monkeypatch):
    fake_client(monkeypatch, lambda **kwargs: SimpleNamespace(choices=[]))
    with pytest.raises(llm.LLMError, match="không trả về"):
        llm.chat([])
