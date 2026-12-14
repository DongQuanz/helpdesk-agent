# Helpdesk Agent · Sợi Mây

Agent trả lời khách hàng cho **Sợi Mây**, một shop thời trang online hư cấu bán áo, quần và váy linen.
Mọi đơn hàng, sản phẩm và số điện thoại trong repo đều là dữ liệu giả.

## 5 loại yêu cầu khách hay gửi

| # | Loại yêu cầu | Ví dụ | `intent` |
|---|---|---|---|
| 1 | Tra tình trạng đơn hàng | "Đơn SM1024 của mình tới đâu rồi?" | `order_status` |
| 2 | Hỏi còn hàng, còn size không | "Áo sơ mi linen trắng còn size M không shop?" | `stock_check` |
| 3 | Đổi trả, hoàn tiền | "Áo bị rách, mình muốn hoàn tiền đơn SM1031." | `return_refund` |
| 4 | Hỏi chính sách giao hàng, đổi trả, chọn size | "Mua bao nhiêu thì được miễn phí ship?" | `policy_question` |
| 5 | Khiếu nại, báo sự cố | "Shipper báo đã giao mà mình chưa nhận được gì." | `complaint` |

Tin nhắn không thuộc năm loại trên được xếp vào `other`.

## Phân loại ý định

[`helpdesk/intent.py`](helpdesk/intent.py) định nghĩa schema Pydantic `CustomerRequest`:

| Field | Kiểu | Ràng buộc |
|---|---|---|
| `intent` | một trong 6 giá trị ở trên | enum |
| `order_id` | chuỗi hoặc `null` | `SM` + 4 chữ số; tự chuẩn hóa `sm-1024` thành `SM1024` |
| `phone` | chuỗi hoặc `null` | 10 chữ số, bắt đầu bằng 0; tự chuẩn hóa `+84 901 234 567` |

Output sai schema, hoặc có mã đơn hay số điện thoại không nằm trong tin nhắn, sẽ được gửi lại cho model
kèm thông báo lỗi để sửa một lần. Vẫn sai thì báo lỗi chứ không đoán.

## Tool

Cả hai tool trong [`helpdesk/tools.py`](helpdesk/tools.py) chỉ đọc dữ liệu giả ở [`data/`](data/), không ghi gì.

| Tool | Tham số | Trả về |
|---|---|---|
| `get_order` | `order_id` | Trạng thái, sản phẩm, ngày giao. Không trả tên và số điện thoại của khách. |
| `check_stock` | `product`, `size` (tùy chọn) | Giá và số lượng còn. Phân biệt hết hàng với không sản xuất size đó. |

Tham số được kiểm tra bằng Pydantic trước khi chạy. Lỗi luôn kèm `hint` cho biết nên làm gì tiếp.

## Vòng lặp agent

[`helpdesk/agent.py`](helpdesk/agent.py): phân loại tin nhắn, rồi lặp *model chọn bước tiếp theo → harness chạy tool →
đưa kết quả lại cho model*. Harness quyết định khi nào dừng, không hỏi model "xong chưa":

| `status` | Khi nào | Khách nhận được |
|---|---|---|
| `done` | Model trả lời và không gọi thêm tool | Câu trả lời của model |
| `budget_exhausted` | Đã gọi model 6 lượt (`MAX_STEPS`) mà chưa có câu trả lời | Lời xin lỗi, mời liên hệ nhân viên |
| `loop_detected` | Cùng một lời gọi (tool, tham số) xuất hiện lần thứ 3 (`MAX_REPEATS = 2`) | Như trên |
| `empty_answer` | Model trả lời rỗng | Như trên |
| `unclassified` | Không phân loại được tin nhắn | Như trên |

## Cách chạy

Cần Python 3.10 trở lên và một endpoint tương thích OpenAI có hỗ trợ tool calling và JSON schema.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # rồi điền LLM_BASE_URL và FITAI_API_KEY

python -m helpdesk.agent "Đơn SM1024 của mình tới đâu rồi?"
python -m helpdesk.agent --max-steps 1 "Đơn SM1024 của mình tới đâu rồi?"   # xem agent dừng vì hết ngân sách
```

Chạy lại 3 câu hỏi mẫu, output lưu ở [`runs/buoi1.txt`](runs/buoi1.txt):

```bash
python run_samples.py
```

Test dùng model giả nên không cần mạng và API key:

```bash
python -m pytest
```

## Giới hạn đã biết

- Agent chỉ tra cứu. Đổi trả, hoàn tiền, khiếu nại và câu hỏi chính sách đều được mời liên hệ nhân viên.
- Mỗi câu hỏi được xử lý độc lập, agent chưa nhớ hội thoại trước.
- Ai biết mã đơn cũng tra được trạng thái đơn đó. Số điện thoại được trích ra nhưng chưa dùng để xác minh chủ đơn.
- Bộ phát hiện lặp chỉ bắt lời gọi trùng hệt. Model đổi tham số liên tục thì bị chặn bởi ngân sách bước.
