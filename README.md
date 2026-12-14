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
