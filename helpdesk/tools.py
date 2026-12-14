"""Hai tool đọc trên dữ liệu giả JSON: tra đơn hàng và tra tồn kho.

Mọi tool trả về dict. Khi không có kết quả, dict có "error" và "hint" nói rõ nên làm gì tiếp,
để model không gọi lại y hệt lời gọi vừa hỏng.
"""
import json
import unicodedata
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

DATA = Path(__file__).resolve().parents[1] / "data"


class GetOrderArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str = Field(pattern=r"^SM\d{4}$", description="Mã đơn gồm SM và 4 chữ số, ví dụ SM1024")


class CheckStockArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product: str = Field(min_length=2, description="Tên sản phẩm, có thể kèm màu, ví dụ 'áo sơ mi trắng'")
    size: Literal["S", "M", "L", "XL"] | None = Field(None, description="Bỏ trống nếu khách không hỏi size cụ thể")


def _read(name: str) -> list[dict]:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def _words(text: str) -> set[str]:
    """Tách từ, bỏ dấu tiếng Việt, để 'ao so mi' khớp 'Áo sơ mi'."""
    text = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return set("".join(c for c in text if not unicodedata.combining(c)).split())


def get_order(order_id: str) -> dict:
    for order in _read("orders.json"):
        if order["order_id"] == order_id:
            # Model không cần tên và số điện thoại của khách để trả lời, nên không đưa ra.
            return {k: v for k, v in order.items() if k != "customer"}
    return {"error": f"Không có đơn {order_id}", "hint": "Nhờ khách kiểm tra lại mã đơn, đừng tra lại mã này."}


def check_stock(product: str, size: str | None = None) -> dict:
    inventory = _read("inventory.json")
    found = [p for p in inventory if _words(product) <= _words(p["name"])]
    if not found:
        return {
            "error": f"Không có sản phẩm nào khớp '{product}'",
            "hint": "Chọn tên trong available_products, hoặc báo khách là shop không bán sản phẩm này.",
            "available_products": [p["name"] for p in inventory],
        }
    if size is None:
        return {"products": found}
    return {
        "products": [
            {"sku": p["sku"], "name": p["name"], "price_vnd": p["price_vnd"], "size": size,
             "quantity": p["stock"].get(size, 0), "availability": _availability(p, size)}
            for p in found
        ]
    }


def _availability(product: dict, size: str) -> str:
    """Nói thẳng bằng lời, vì model dễ hiểu nhầm quantity = 0 luôn là hết hàng."""
    if size not in product["stock"]:
        in_stock = ", ".join(s for s, quantity in product["stock"].items() if quantity) or "không có"
        return f"mẫu này không sản xuất size {size}; các size đang còn hàng: {in_stock}"
    return "còn hàng" if product["stock"][size] else "tạm hết hàng"


# tên tool -> (hàm, schema tham số, mô tả cho model)
TOOLS = {
    "get_order": (get_order, GetOrderArgs, "Tra trạng thái, sản phẩm và ngày giao của MỘT đơn hàng theo mã đơn."),
    "check_stock": (check_stock, CheckStockArgs, "Tra giá và số lượng còn trong kho của sản phẩm theo tên, có thể lọc theo size."),
}

TOOL_SCHEMAS = [
    {"type": "function", "function": {"name": name, "description": text, "parameters": args.model_json_schema()}}
    for name, (_, args, text) in TOOLS.items()
]


def run_tool(name: str, arguments: str) -> dict:
    """Kiểm tra rồi chạy lời gọi model đề xuất. Lời gọi sai trả về lỗi có gợi ý, không làm hỏng vòng lặp."""
    if name not in TOOLS:
        return {"error": f"Không có tool {name}", "hint": f"Chỉ dùng: {', '.join(TOOLS)}"}
    function, args_model, _ = TOOLS[name]
    try:
        args = args_model.model_validate_json(arguments or "{}")
    except ValidationError as exc:
        details = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'json'}: {e['msg']}" for e in exc.errors())
        return {"error": f"Tham số không hợp lệ: {details}", "hint": "Sửa tham số theo schema, hoặc hỏi khách nếu thiếu thông tin."}
    return function(**args.model_dump())
