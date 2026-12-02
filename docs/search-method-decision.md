# Phương pháp tra cứu đang chạy

**Bản thử thủ công dùng BM25 theo đặc điểm.** Đặt `FOOTAGE_SEARCH_METHOD=exhaustive` để chạy đường đối chứng. “Toàn bộ” là mọi quan sát đã lập chỉ mục trong phạm vi yêu cầu, chẳng hạn camera và khoảng giờ đã chọn.

## Cách hoạt động

1. Đọc khu vực, camera và khoảng giờ ghi trong yêu cầu, rồi áp dụng thêm bộ lọc thủ công nếu có.
2. Qwen tách mô tả ngoại hình thành từng điều kiện. BM25 chọn mốc ứng viên, quy tắc xác minh các đặc điểm rõ và Qwen đọc lại caption nếu ngữ cảnh có thể giải quyết điểm chưa rõ.
3. App xếp thẻ theo số điều kiện có bằng chứng tại cùng một mốc. Kết quả dẫn về ảnh và đoạn video của mốc đó. [Kiến trúc](architecture.md).

## Kết quả đối chiếu

| Phương pháp | Kết quả đã quan sát |
| --- | --- |
| **Qwen chấm toàn bộ** | Đường đối chứng xét mọi quan sát trong phạm vi, giảm rủi ro mất mốc do shortlist. Đổi lại, thời gian tăng theo lượng caption. |
| **BM25 theo đặc điểm** | Ứng viên nhanh nhất trong lượt MEVA 004. Trên MOT17, cả BM25 và Qwen tìm đúng **3/5 ca dương rõ**. Trung vị tra cứu lần lượt là **0,39 và 32,02 giây**. |
| **Dense và hybrid** | Có thể đưa thêm mốc đúng vào shortlist. Trong pilot, lợi thế này chưa tạo thêm ca khớp đủ. Hybrid caption nguyên vẹn ở lượt MEVA 004 giữ 35/36 mốc so với 34/36 của BM25, với cùng kết quả cuối theo ca. |

BM25 là ứng viên thay thế ưu tiên. Trên tập MOT17 nhỏ, vẫn thấy một mốc thiếu bằng chứng được ghi khớp đủ và một điều kiện bị mất nghĩa khi tách câu. Các lỗi này quan trọng hơn chênh lệch về tốc độ khi quyết định cấu hình mặc định. Việc sửa xác minh mũ trắng trên G421 đã được kiểm tra riêng. Cần đo lại các phương pháp trên cùng tập độc lập sau các bản sửa trước khi chốt cấu hình phát hành. [Benchmark 003](benchmark-hybrid.md) · [Benchmark 004](benchmark-followup-004.md).

Nhóm phát triển so các phương pháp qua `scripts/benchmark-hybrid.py`. Người dùng gửi yêu cầu tra cứu qua cùng một giao diện.
