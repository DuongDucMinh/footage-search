# Kế hoạch thử nghiệm · Caption và tra cứu hybrid trên Mac

Trạng thái **đã triển khai và chạy pilot**. [Spec 003](../../docs/specs/003-caption-and-hybrid-search.md) giữ hành vi và tiêu chí pilot. [Kiến trúc](../../docs/architecture.md#hợp-đồng-của-pilot-hybrid) giữ hợp đồng giữa worker, chỉ mục và API. [Báo cáo benchmark](../../docs/benchmark-hybrid.md) ghi cấu hình, số đo và quyết định.

## Baseline và phạm vi

- Quét kho local ở thời điểm khảo sát có **114 caption**, gồm **105** ở `school`. Đường hiện tại dự kiến gọi Qwen 28 lần cho một truy vấn thành công trên toàn khu vực, gồm một lần tách câu và 27 lô chấm. Đây là số lượt gọi suy ra từ mã và dữ liệu. Lập chỉ mục clip G421 dài 24 giây từng ghi khoảng 322 giây VLM trong 326 giây tổng. Số liệu này mô tả thời gian, còn mức tiêu thụ điện và nhiệt độ chưa được đo.
- Phép thử FTS5 tạm trong bộ nhớ trên caption nguyên vẹn của G507 trả 0 mốc cho `điện thoại` và 4 mốc cho `"smartphone" OR "phone"`. Đây là kiểm tra từ khóa, chưa phải kết quả chất lượng của hybrid hoặc dense.
- Pilot dùng snapshot MEVA trên Mac, embedding trên CPU của Mac và Ollama/Qwen trên một NVIDIA L4 qua SSH/IAP. Tách phép đo sinh caption khỏi retrieval. Dùng caption cũ để tạo chỉ mục thử nghiệm, thử prompt mới trên crop đã lưu trước khi nạp lại kho.

## Thứ tự triển khai

| Bước | Đầu ra kiểm chứng được | ID |
| --- | --- | --- |
| 1 · Đo đường hiện tại | Thêm trace cho worker và search. Lưu snapshot clip, caption, cấu hình, số lượt gọi model và thời gian theo bước. Dùng cùng danh sách truy vấn cho các phương án. | OBS-01 |
| 2 · Thử sinh caption | So caption tự do, một fact trên mỗi dòng `quan hệ \| mô tả` và JSON ngắn trên cùng crop. Dùng cùng trọng số VLM. Đối chiếu đặc điểm nhìn rõ, vật gắn với người, tỷ lệ lỗi định dạng và thời gian sinh. Chọn đầu ra có thể tách bằng Python. | CAP-01/02 |
| 3 · Tạo hai chỉ mục | Tạo SQLite FTS5/BM25 và vector chuẩn hóa từ caption nguyên vẹn hoặc chunk. Dùng `multilingual-e5-small` làm baseline dense. Backfill có phiên bản và cache đầu ra. Quy mô hiện tại cho phép so cosine trực tiếp trên tập đã lọc. | RET-01/02 |
| 4 · Chạy retrieval và xác minh | Truy xuất theo từng điều kiện, gộp chunk theo `evidence_id`, thử RRF cho hybrid. Giữ ứng viên khớp một phần. Chấm ca rõ bằng quy tắc và gọi Qwen cho những ca có đủ văn bản để giải nghĩa. Pilot đề xuất tối đa 12 quan sát dành cho Qwen, tương đương tối đa ba lô chấm cỡ bốn, cộng lượt tách query nếu cache chưa có. | RET-01/03/04 |
| 5 · So sánh và chọn đường mặc định | Chạy ma trận, mở ảnh tại các ca bất đồng và ghi kết quả theo phiên bản. Chọn cấu hình sau khi kiểm tra chất lượng, tải model và thời gian trên cùng Mac. | RET-01/02/03/04 · OBS-01 |

## Ma trận so sánh

1. Chạy **BM25, dense và BM25 + dense** trên cả **caption nguyên vẹn và chunk**. Dùng chung phạm vi, điều kiện đã tách, shortlist budget, verifier và quy tắc điểm. Đo retrieval trước, sau đó đo toàn luồng. Giữ **Qwen chấm toàn bộ** làm đối chứng riêng.
2. Trong nhánh dense, so điều kiện **Việt → chunk Anh** với **Anh → chunk Anh** dựa trên cùng index. Nhánh BM25 dùng cụm tiếng Anh, ưu tiên biến thể đồng nghĩa vẫn giữ màu, loại vật và quan hệ. Ứng viên mỗi điều kiện được hợp theo mốc. Thử RRF trên các thứ hạng đã khử trùng theo mốc rồi giữ chỗ cho ứng viên khớp một phần.
3. Dùng một tập nhỏ truy vấn có mốc tham chiếu đã xem. Gồm ca đồng nghĩa, sai màu, vật ở nền, che khuất, hai đặc điểm rời mốc và câu tách sai. Ghi recall của shortlist trên các mốc đã đối chiếu và kết quả xếp hạng sau xác minh. Tập này giúp kiểm tra hồi quy mà không cần gắn nhãn toàn bộ footage.
4. Ghi độ trễ nạp lạnh và đã nạp model, số lượt gọi/token Qwen, thời gian lập chỉ mục bổ sung và lỗi theo giai đoạn. Chốt tiêu chí chấp nhận trước khi xem kết quả cuối. Chỉ đổi mặc định khi cấu hình thử giữ được các mốc tham chiếu, qua ca đối chứng về 100% sai do ghép bằng chứng và giảm đáng kể công việc Qwen. Ghi phần chưa được kiểm chứng nếu mẫu nhỏ.

## Tracing

- Lập chỉ mục có trace cho transcode, detection/tracking, sinh caption, parse/chunk, keyword index, embedding và publish. Ghi số quan sát, lỗi định dạng, model, phiên bản và thời gian.
- Tra cứu có trace cho phạm vi, tách câu, BM25, dense, hợp thứ hạng, xác minh và xếp thẻ. Ghi số ứng viên vào/ra, danh sách mốc và thứ hạng khi debug, lý do loại, cache hit, thời gian chờ và số token/lượt gọi model.
- Dùng ID và số lượng cho log thường. Chỉ ghi prompt/caption đầy đủ trong phiên debug được bật cho dữ liệu thử. Giữ log, chỉ mục và footage ngoài Git.
- Dùng span theo [OpenTelemetry](https://opentelemetry.io/docs/concepts/signals/traces/) và xuất trace local trong pilot. Ghi trường token và thời gian xử lý model khi có trong phản hồi [Ollama](https://docs.ollama.com/api/chat), cùng thời gian chờ và thời gian toàn request của ứng dụng.
