"""Phân loại ý định: tin nhắn của khách -> dữ liệu có schema mà code rẽ nhánh được."""
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from helpdesk.llm import chat


class CustomerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent: Literal["order_status", "stock_check", "return_refund", "policy_question", "complaint", "other"]
    # Không đặt default: model phải trả đủ ba field, thiếu thông tin thì ghi null.
    order_id: str | None = Field(pattern=r"^SM[0-9]{4}$")
    phone: str | None = Field(pattern=r"^0[0-9]{9}$")

    @field_validator("order_id", mode="before")
    @classmethod
    def normalize_order_id(cls, value):
        return re.sub(r"[\s\-#]", "", value).upper() if isinstance(value, str) else value

    @field_validator("phone", mode="before")
    @classmethod
    def normalize_phone(cls, value):
        if not isinstance(value, str):
            return value
        return re.sub(r"^(\+84|84(?=\d{9}$))", "0", re.sub(r"[\s.\-()]", "", value))


# Schema gửi qua response_format chỉ ràng buộc output, nên nghĩa của từng intent phải nằm trong prompt.
SYSTEM = """Bạn phân loại tin nhắn khách gửi shop thời trang Sợi Mây. Trả về JSON đúng schema.

intent là một trong:
- order_status: hỏi tình trạng, vị trí, ngày giao của một đơn
- stock_check: hỏi sản phẩm còn hàng, còn size, còn màu, giá bao nhiêu
- return_refund: muốn đổi, trả hoặc hoàn tiền cho hàng đã mua
- policy_question: hỏi quy định chung về phí ship, thời hạn đổi trả, cách chọn size
- complaint: khiếu nại, báo sự cố như giao thiếu, chưa nhận được hàng, thái độ phục vụ
- other: không thuộc các loại trên

order_id có dạng SM và 4 chữ số, phone có 10 chữ số.
Chỉ trích giá trị có trong tin nhắn, không có thì để null, không tự đoán."""


def _find_invented(request: CustomerRequest, message: str) -> str | None:
    """Schema chỉ kiểm tra cấu trúc, nên phải tự kiểm tra giá trị có thật sự nằm trong tin nhắn."""
    orders = {
        CustomerRequest.normalize_order_id(match.group())
        for match in re.finditer(r"(?<!\w)SM[\s#-]*[0-9]{4}(?!\w)", message, re.IGNORECASE)
    }
    phones = {
        CustomerRequest.normalize_phone(match.group())
        for match in re.finditer(
            r"(?<![\w+])(?:\+84|84|0)(?:[\s.()-]*[0-9]){9}(?![\s.()-]*[0-9])(?!\w)", message
        )
    }
    if request.order_id and request.order_id not in orders:
        return f"order_id: {request.order_id} không có trong tin nhắn"
    if request.phone and request.phone not in phones:
        return f"phone: {request.phone} không có trong tin nhắn"
    return None


def classify(message: str, llm=chat, max_attempts: int = 2) -> CustomerRequest:
    """Phân loại một tin nhắn; output sai thì gửi lại lỗi cho model sửa, hết lượt thì báo lỗi."""
    if max_attempts < 1:
        raise ValueError("max_attempts phải lớn hơn 0")
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": message}]
    error = None
    for _ in range(max_attempts):
        raw = llm(messages, json_schema=CustomerRequest.model_json_schema()).content or ""
        try:
            request = CustomerRequest.model_validate_json(raw)
            error = _find_invented(request, message)
        except ValidationError as exc:
            error = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'json'}: {e['msg']}" for e in exc.errors())
        if error is None:
            return request
        messages += [
            {"role": "assistant", "content": raw},
            {"role": "user", "content": f"Output chưa hợp lệ: {error}. Trả lại JSON đúng schema."},
        ]
    raise ValueError(f"Không phân loại được sau {max_attempts} lần: {error}")
