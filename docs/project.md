# Phạm vi dự án

Người tra soát có video đã ghi và cần tìm lại đoạn xuất hiện của một người theo mô tả, chẳng hạn “áo đỏ và đeo ba lô đen”. Họ cần danh sách kết quả và có thể mở đoạn video để đối chiếu.

## MVP đầu tiên · Demo local trên Mac

Người phụ trách nạp clip công khai vào kho theo khu vực và camera. Người tra soát nhập mô tả ngoại hình tiếng Việt, tìm trên cả khu vực hoặc lọc camera/clip, rồi mở video từ các thẻ xếp theo mức khớp. Dùng một tập nhỏ clip MEVA làm dữ liệu demo và kiểm tra bằng chứng trực tiếp trên video. Xem [spec 002](specs/002-local-multi-camera-mvp.md) và [kế hoạch triển khai MVP](../.claude/plans/local-multi-camera-mvp.md).

| Mốc | Kết quả kiểm chứng được | Trạng thái |
| --- | --- | --- |
| M0 · Cấu trúc làm việc | Codex nhận hướng dẫn dự án và skill, repo có tài liệu và một spec thử | Đã thiết lập |
| M1 · Tra soát dữ liệu giả lập | Tìm ứng viên, tính điểm, xếp hạng và giữ đúng nguồn/mốc bằng chứng trên fixture | Đã kiểm tra qua API và trình duyệt (MVP-02/04/05/06) |
| M2 · Lập chỉ mục video | Nạp clip MEVA và tạo quan sát theo thời gian qua detection, tracking và VLM local | Đã chạy hai đoạn MEVA (MVP-01) |
| MVP · Demo tích hợp | Tra cứu tiếng Việt trên nhiều camera và mở đúng đoạn từ thẻ kết quả trên Mac | Đã demo hai camera (MVP-03/06/07) |
| Pilot · Caption và hybrid search | So chất lượng caption, BM25, dense và hybrid, có trace từng bước | Đã có cấu hình để thử, dữ liệu đo và dashboard. [Spec 003](specs/003-caption-and-hybrid-search.md) · [Báo cáo benchmark](benchmark-hybrid.md) |

M1 và M2 là các bước kỹ thuật trong cùng MVP. Nhận diện khuôn mặt, nối danh tính qua nhiều camera, truy vấn chuỗi hành động, live streaming và deploy nằm ngoài phạm vi demo đầu tiên.

## Bằng chứng demo local

Ngày 26/11/2026, PM kiểm tra working tree trên base `fe28de0`. Bốn kiểm thử tự động đạt. Chrome xác nhận thứ tự thẻ 100%/67%/67%/33%, trạng thái chưa xác minh và trái với mô tả, lọc camera, mở đúng mốc hai nguồn và trả focus sau khi đóng player.

Hai đoạn MEVA dài 22 giây, trích từ giây 20 đến giây 42 của `G639` và `G336` trong khu vực `school`, đã được lập chỉ mục trên Mac bằng YOLO11n, ByteTrack và Qwen3-VL 2B. Thời gian lập chỉ mục trong lượt kiểm tra là khoảng 45 và 26 giây. Truy vấn “người mặc quần tối màu” mất khoảng 4,2 giây, trả bảy thẻ từ hai camera. PM kiểm tra mở một thẻ mỗi camera trên Chrome. Demo dùng mốc tương đối của đoạn trích vì chưa xác minh múi giờ nguồn.

Còn mở độ chính xác tổng thể, recall, hành vi trên clip dài và khả năng phát hiện thay đổi ngoại hình ngắn. Xem [cách chạy trên macOS và Windows](setup.md).
