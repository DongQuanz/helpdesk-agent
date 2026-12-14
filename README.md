# Helpdesk Agent · Sợi Mây

[![Tests](https://github.com/DongQuanz/helpdesk-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/DongQuanz/helpdesk-agent/actions/workflows/tests.yml)

Agent trả lời khách hàng cho **Sợi Mây**, một shop thời trang online hư cấu bán áo, quần và váy linen.
Mọi đơn hàng, sản phẩm và số điện thoại trong repo đều là dữ liệu giả.

## Luồng xử lý

```mermaid
flowchart TD
    A[Tin nhắn khách] --> B[Phân loại bằng schema Pydantic]
    B --> C{Output hợp lệ và thông tin có trong tin nhắn?}
    C -->|Sai| D[Sửa tối đa một lần]
    D --> C
    C -->|Đúng| E[Model chọn trả lời hoặc gọi tool]
    E -->|Trả lời| F[Kết thúc]
    E -->|Gọi tool| G{Còn ngân sách và chưa lặp?}
    G -->|Có| H[Kiểm tra tham số, đọc JSON, trả observation]
    H --> E
    G -->|Không| I[Dừng, mời liên hệ nhân viên]
    D -->|Vẫn sai| I
```

Model chọn hành động; code kiểm tra schema, chạy tool và quyết định dừng.
Hai tool chỉ đọc file JSON cục bộ, không có quyền sửa đơn, hoàn tiền hay gửi thông báo.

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
Việc đối chiếu kiểm tra **toàn bộ mã/số**: `1024` riêng lẻ, `SM10245` hay bốn số cuối của SĐT
không được dùng làm bằng chứng cho mã đơn `SM1024`.

## Tool

Cả hai tool trong [`helpdesk/tools.py`](helpdesk/tools.py) chỉ đọc dữ liệu giả ở [`data/`](data/), không ghi gì.

| Tool | Tham số | Trả về |
|---|---|---|
| `get_order` | `order_id` | Trạng thái, sản phẩm, ngày giao. Không trả tên và số điện thoại của khách. |
| `check_stock` | `product`, `size` (tùy chọn) | Giá và số lượng còn. Phân biệt hết hàng với không sản xuất size đó. |

Tham số được kiểm tra bằng Pydantic trước khi chạy. Lỗi luôn kèm `hint` cho biết nên làm gì tiếp.
Tìm sản phẩm không phân biệt hoa thường, dấu tiếng Việt và dấu câu; size `m` được chuẩn hóa thành `M`.
Tên chỉ có khoảng trắng hoặc dấu câu bị từ chối. Nếu tìm chưa khớp, agent nhờ khách xác nhận tên,
không tự đổi sang sản phẩm khác. Tên ngắn như `áo sơ mi` trả mọi mẫu khớp để tránh tự đoán màu.

## Vòng lặp agent

[`helpdesk/agent.py`](helpdesk/agent.py): phân loại tin nhắn, rồi lặp *model chọn bước tiếp theo → harness chạy tool →
đưa kết quả lại cho model*. Harness quyết định khi nào dừng, không hỏi model "xong chưa":

| `status` | Khi nào | Khách nhận được |
|---|---|---|
| `done` | Model trả lời và không gọi thêm tool | Câu trả lời của model |
| `budget_exhausted` | Đã gọi model 6 lượt (`MAX_STEPS`) mà chưa có câu trả lời | Lời xin lỗi, mời liên hệ nhân viên |
| `tool_budget_exhausted` | Đã chạy 8 lời gọi tool (`MAX_TOOL_CALLS`), model tiếp tục yêu cầu tool | Như trên |
| `loop_detected` | Cùng một lời gọi (tool, tham số) xuất hiện lần thứ 3 (`MAX_REPEATS = 2`) | Như trên |
| `empty_answer` | Model trả lời rỗng | Như trên |
| `unclassified` | Không phân loại được tin nhắn | Như trên |
| `llm_error` | Thiếu cấu hình, lỗi kết nối, timeout hoặc API trả lỗi | Như trên; báo cáo có gợi ý kiểm tra cấu hình/hạn mức |

Ngân sách phân loại tách khỏi vòng lặp: tối đa **2 + 6 = 8 request model** cho mỗi câu hỏi.
Mỗi request có timeout 60 giây, tối đa 1.000 token đầu ra; SDK không tự retry ngoài ngân sách.
Giới hạn 8 tool áp dụng cả khi model đề xuất nhiều tool trong cùng một lượt.
Detector so sánh tham số sau chuẩn hóa, nên đổi thứ tự JSON, bỏ `size: null` hay đổi `m` thành `M`
không tránh được phát hiện lặp. Báo cáo ghi số lượt phân loại, lượt vòng lặp và số tool thực sự đã chạy.

## Cách chạy

Cần Python 3.10 trở lên và một endpoint tương thích OpenAI có hỗ trợ tool calling và JSON schema.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # rồi điền LLM_BASE_URL và FITAI_API_KEY

python -m helpdesk.agent "Đơn SM1024 của mình tới đâu rồi?"
python -m helpdesk.agent --max-steps 1 "Đơn SM1024 của mình tới đâu rồi?"   # xem agent dừng vì hết ngân sách
python -m helpdesk.agent --max-tool-calls 1 "Tra đơn SM1024 và tồn kho váy maxi"
```

CLI trả exit code `0` khi `done`, `1` khi agent dừng mà chưa hoàn tất; tham số ngân sách phải lớn hơn 0.
Thiếu API key được báo bằng `llm_error`, không cần sửa mã nguồn. Endpoint và key đọc từ biến môi trường
hoặc `.env` trong thư mục repo; biến môi trường có ưu tiên cao hơn. API key không được ghi vào báo cáo.

Chạy lại 3 câu hỏi mẫu, output lưu ở [`runs/buoi1.txt`](runs/buoi1.txt):

```bash
python run_samples.py
python run_samples.py --output /tmp/soi-may-demo.txt
```

File mẫu ghi rõ model và thời điểm UTC, chứa phân loại, trace tool, lý do dừng và câu trả lời.
Chỉ thay file khi **cả 3 câu đều `done`**; một lượt chạy lỗi không ghi đè bằng chứng thành công trước đó.
Ba tình huống minh họa: tra đơn có SĐT, hỏi size không sản xuất và yêu cầu hoàn tiền ngoài khả năng agent.

Test dùng model giả nên không cần mạng và API key:

```bash
python -m pytest
python -m pytest tests/test_agent.py -v  # xem riêng các ca dừng và ngân sách
```

GitHub Actions chạy test trên Python 3.10 và 3.12, không dùng API key.
Các ca kiểm thử bao gồm trích sai mã/số, sửa JSON sai schema, truy vấn kho rỗng,
tool không tồn tại, nhiều tool trong một lượt, lặp sau chuẩn hóa, hết ngân sách và lỗi API giữa chừng.
Test kiểm tra hành vi harness với model giả; file mẫu minh họa một lần chạy model thật,
không phải phép đo độ chính xác tổng quát của model.

## Đối chiếu bài thực hành

| Phần | Mã nguồn / minh chứng | Commit ban đầu |
|---|---|---|
| Doanh nghiệp hư cấu và 5 loại yêu cầu | Bảng đầu README | `690ce36` |
| Schema `intent`, `order_id`, `phone` | [`helpdesk/intent.py`](helpdesk/intent.py) | `1d42662` |
| Hai tool tra JSON | [`helpdesk/tools.py`](helpdesk/tools.py), [`data/`](data/) | `42a376f` |
| Vòng lặp, ngân sách bước, phát hiện lặp | [`helpdesk/agent.py`](helpdesk/agent.py) | `81c36e4` |
| Chạy 3 câu mẫu | [`run_samples.py`](run_samples.py), [`runs/buoi1.txt`](runs/buoi1.txt) | `e626e50` |

Mỗi phần có commit riêng; các cải tiến tiếp theo cũng được tách theo chức năng.

## Giới hạn đã biết

- Agent chỉ tra cứu. Đổi trả, hoàn tiền, khiếu nại và câu hỏi chính sách đều được mời liên hệ nhân viên.
- Mỗi câu hỏi được xử lý độc lập, agent chưa nhớ hội thoại trước.
- Ai biết mã đơn cũng tra được trạng thái đơn đó. Số điện thoại được trích ra nhưng chưa dùng để xác minh chủ đơn.
- Bộ phát hiện lặp bắt tham số trùng sau chuẩn hóa, chưa hiểu mọi cách diễn đạt đồng nghĩa của tên sản phẩm.
  Model đổi truy vấn liên tục thì bị chặn bởi ngân sách bước hoặc tổng số tool.
- Câu trả lời tự nhiên vẫn do model viết, chưa có bộ kiểm chứng từng khẳng định sau khi sinh câu trả lời.
