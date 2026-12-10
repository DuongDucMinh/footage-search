# Pilot hiệu năng local · 07-12-2026

## Câu hỏi và giới hạn

Feedback của partner: clip 1 giây nạp 665,4 giây, trong đó caption 655,2 giây; query đầu 9,59 giây, lặp 1,86 giây trên i5-10310U/CPU. Caption chiếm 98,47% tổng ingest. Chưa có trace, số crop, cấu hình và tải máy của lượt đó, nên không thể quy riêng chi phí cho inference CPU, tải model, số track hoặc phiên bản.

Pilot mới dùng Mac Apple Silicon cho Python và model `qwen3-vl:2b-instruct` Q4_K_M trên VPS qua tunnel đang có; không đo trên máy i5. HEAD `79bf514`; checkout có các thay đổi chưa commit của phiên khác, không sửa ứng dụng. Model trên VPS được xác nhận chưa nạp trước thử nghiệm. Các kết quả không dự đoán tốc độ CPU partner.

## Phép thử caption

Dùng bốn crop MEVA có mô tả tham chiếu từ `data/benchmarks/meva-caption-reference-003.json`. Hai lượt mỗi crop cho ba cấu hình, thứ tự trộn seed 483, tổng 24 yêu cầu tuần tự. Giữ prompt `free_target`, temperature 0, context 4096. So cạnh tối đa 560/280 px với giới hạn 160 token và 560 px với 48 token. Script và phản hồi đầy đủ tại `data/benchmarks/performance-trial-20261207/` (dữ liệu ngoài Git). Có nén lại JPEG cho cả ba cấu hình; đây không phải kiểm thử trực tiếp từng byte được worker gửi. Thời gian đo từ client qua tunnel. Có thể có tải đồng thời không kiểm soát trên VPS.

| Cấu hình | Lượt | Trung vị thời gian | Token đầu ra | Nhóm từ tham chiếu |
| --- | ---: | ---: | ---: | ---: |
| 560 px, 160 token | 8 | 0,588 s | 31–39 | 14/14 |
| 280 px, 160 token | 8 | 0,565 s | 31–39 | 14/14 |
| 560 px, 48 token | 8 | 0,548 s | 31–39 | 14/14 |

Nhóm từ tính trên bốn crop lặp hai lượt: 7 nhóm/lượt. Cả 24 đầu ra kết thúc bình thường; crop có cốc nền không nhắc cốc. Các nhóm từ là chỉ báo hạn chế, không xác minh mọi đặc điểm hoặc quan hệ và không chứng minh độ chính xác chung.

**Không thể kết luận thu nhỏ ảnh cải thiện tốc độ:** kích thước gốc của cả bốn crop lần lượt 97×254, 249×244, 120×247 và 223×193, đều dưới 280 px. Do vậy hai ngưỡng không làm thay đổi độ phân giải. Giới hạn 48 không cắt bất kỳ đầu ra nào; chênh lệch thời gian nhỏ chưa cho thấy lợi ích và có thể chỉ là nhiễu. Cần thử crop lớn thực sự và trường hợp mô tả dài hơn, trên CPU đích, trước khi đổi các tham số.

Lượt đầu là cấu hình 560/48: 4,01 giây, trong đó Ollama báo tải model 2,88 giây; đây là một quan sát lạnh, không phải trung bình. Các lượt sau diễn ra khi model đã nạp. Không so trực tiếp con số này với query đầu của partner.

## Phân tích lại workload chín video

Đọc trace và quan sát từ `data/benchmarks/golden-v4-20261206/library/`, đã được nạp trước pilot này với khoảng cách 6 giây. Không nạp lại video. Mỗi observation tương ứng một lượt caption trong chín trace. Tổng cộng 764 observation và 542 track trong phạm vi run; track không tương đương người duy nhất. 58 observation có mốc dưới 1 giây cộng trên chín clip; đây là dữ liệu nhiều clip, không phải số của partner.

| Clip | Thời lượng | Caption | Thời gian caption | Track |
| --- | ---: | ---: | ---: | ---: |
| MOT17-01 | 15 s | 58 | 64,29 s | 54 |
| MOT17-03 | 50 s | 291 | 250,21 s | 181 |
| MOT17-05 | 59,79 s | 207 | 180,79 s | 190 |
| MEVA-G509 | 42,92 s | 102 | 92,82 s | 49 |
| MEVA-G506 | 42,92 s | 9 | 8,40 s | 6 |
| MEVA-G436 | 35 s | 73 | 61,42 s | 48 |
| MEVA-G341 | 35 s | 3 | 2,46 s | 3 |
| MEVA-G420 | 40 s | 8 | 6,81 s | 3 |
| MEVA-G340 | 35 s | 13 | 11,32 s | 8 |

Replay *chỉ các mốc caption đã tồn tại*, giữ mốc đầu mỗi track và bỏ các mốc tiếp theo cách mốc được giữ dưới 12 hoặc 30 giây: còn lần lượt **613/764** (giảm 19,8%) và **545/764** (giảm 28,7%). Đây không phải chạy lại detector/model hay đo chất lượng, cũng không chứng minh các mốc chọn sẽ giữ nguyên nếu chạy pipeline khác. Mốc ngắn có thể mất; không suy ra chất lượng tra cứu từ số caption. Riêng MOT17-05: 207 xuống 196 ở 12 giây, vì nhiều track chỉ có một caption. Do mỗi track mới vẫn có mốc đầu, chỉ tăng interval không giải quyết chi phí của cảnh đông hoặc track phân mảnh.

## Hướng đề xuất

1. Lấy trace partner để tính số crop, tổng model calls, thời gian tải và request, model tag, số token và thời gian từng bước; kiểm tra Ollama CPU/GPU và RAM. Với i5 chạy CPU, đo một clip ít người và một clip đông người, lặp lạnh/nóng, song song thu số track. Không dùng thời gian VPS làm ngưỡng cam kết cho máy đó.
2. Ưu tiên đo và cải thiện số lần caption phát sinh do track ngắn hoặc trùng trong cùng video; trước tiên phân tích nguyên nhân phân mảnh và chất lượng crop. Chỉ gộp khi có căn cứ cùng track/mốc và không chuyển bằng chứng giữa các người hay thời điểm. Cần so chất lượng truy vấn, bỏ sót và mốc bằng chứng trước khi chọn giải pháp.
3. Đo crop lớn với nhiều ngưỡng và đầu ra dài với giới hạn token khác nhau; đánh giá caption trực tiếp trên ảnh cùng false match/unknown, thay vì dựa riêng vào alias. Thử model hoặc backend CPU khác chỉ khi kiểm soát model, định lượng và chất lượng. Không tự động thay đổi cấu hình trên cơ sở pilot này.
4. Tách latency parser/retrieval/verifier, đo câu khác nhau và câu lặp với model lạnh/nóng; xác định số lượt gọi và thời gian tải model trước khi đề xuất cache hay text model khác.

Các kiểm thử dự án tại checkout hiện tại: `99 passed` (`.venv/bin/python -m pytest -q`); `git diff --check` đạt trước khi tạo báo cáo. Chưa kiểm chứng end-to-end trên máy partner, chưa xác định nguyên nhân cụ thể của lượt feedback và chưa đổi mặc định.
