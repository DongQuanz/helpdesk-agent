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
