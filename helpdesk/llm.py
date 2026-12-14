"""Lớp mỏng gọi model qua API tương thích OpenAI. Cấu hình đọc từ biến môi trường hoặc .env."""
import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def _load_env(path: Path = ENV_FILE) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def chat(messages: list[dict], tools: list[dict] | None = None, json_schema: dict | None = None):
    """Gọi model một lượt và trả về message của nó (có .content và .tool_calls)."""
    from openai import OpenAI

    _load_env()
    missing = [k for k in ("LLM_BASE_URL", "FITAI_API_KEY") if not os.environ.get(k)]
    if missing:
        raise SystemExit(f"Thiếu cấu hình {', '.join(missing)}: xem .env.example")

    params = {"model": os.environ.get("LLM_MODEL") or "Qwen-27B", "messages": messages, "temperature": 0}
    if tools:
        params["tools"] = tools
    if json_schema:
        params["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "output", "schema": json_schema, "strict": True},
        }
    client = OpenAI(base_url=os.environ["LLM_BASE_URL"], api_key=os.environ["FITAI_API_KEY"], timeout=60)
    return client.chat.completions.create(**params).choices[0].message
