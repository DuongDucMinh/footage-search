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
| Pilot · Caption và hybrid search | So chất lượng caption, BM25, dense và hybrid, có trace từng bước | Đã có cấu hình để thử, dữ liệu đo và dashboard. [Spec 003](specs/003-caption-and-hybrid-search.md) · [Benchmark 003](benchmark-hybrid.md) · [Thử nghiệm 005](benchmark-retrieval-005.md) |

M1 và M2 là các bước kỹ thuật trong cùng MVP. Nhận diện khuôn mặt, nối danh tính qua nhiều camera, truy vấn chuỗi hành động, live streaming và deploy nằm ngoài phạm vi demo đầu tiên.

## Demo khoanh vùng và bằng chứng

Ngày 23/12/2026, bản demo bổ sung trang mở đầu tương tác, lọc theo vùng vẽ trên một clip đã nạp và dòng thời gian theo video. [Kịch bản và kiểm chứng M004](demo-region.md) ghi kết quả thử với Qwen, các giới hạn và cách tái hiện trên kho giả lập. [Spec 002](specs/002-local-multi-camera-mvp.md) ghi các ca HOME, ROI, UX và TIME.

## Demo bổ sung · Camera trực tiếp và cloud

[Spec 004](specs/004-live-camera-demo.md) mở rộng riêng sau MVP đầu: cùng app có upload và webcam, vừa thu vừa tra cứu dữ liệu đã công bố, lưu toàn bộ phiên live và bằng chứng trên VPS hiện có. [Kế hoạch](../.claude/plans/live-camera-cloud-demo.md) giữ phạm vi, thứ tự và LIVE-01–15; [UX](live-camera-ux.md) ghi hành vi nút, trạng thái và player. Đây là demo, chưa cam kết hiệu năng hoặc độ phủ lớp 60 người. Luồng upload tiếp tục là phương án dùng khi live chưa ổn định; không tách thành app khác.

Bản đầu 09/12 có kiểm tra Chrome camera giả lập và smoke VPS/Qwen thật bằng dữ liệu tổng hợp. [Lượt điều chỉnh](live-library-revision-20261209.md) đưa nạp/thu vào Kho, giữ phiên để tra lại và cho chọn một hoặc cả hai nguồn. [Pilot video thật ngày 10/12](live-real-test-20261210.md) thu 181,733 giây, 91 segment liên tục, lưu/xem/tìm được sau restart app/cloud. [Kiểm chứng ngày 11/12](live-garment-ownership-tracking-audit-20261211.md) ghi nhận sửa trang phục, bbox và giới hạn backfill TRO-1. Trạng thái VM thay đổi theo phiên; xem [hướng dẫn khởi động](live-startup.md). Chưa nghiệm thu chất lượng cảnh lớp 60 người và hiệu năng phiên 15–30 phút.

## Bằng chứng demo local

Ngày 26/11/2026, PM kiểm tra working tree trên base `fe28de0`. Bốn kiểm thử tự động đạt. Chrome xác nhận thứ tự thẻ 100%/67%/67%/33%, trạng thái chưa xác minh và trái với mô tả, lọc camera, mở đúng mốc hai nguồn và trả focus sau khi đóng player.

Hai đoạn MEVA dài 22 giây, trích từ giây 20 đến giây 42 của `G639` và `G336` trong khu vực `school`, đã được lập chỉ mục trên Mac bằng YOLO11n, ByteTrack và Qwen3-VL 2B. Thời gian lập chỉ mục trong lượt kiểm tra là khoảng 45 và 26 giây. Truy vấn “người mặc quần tối màu” mất khoảng 4,2 giây, trả bảy thẻ từ hai camera. PM kiểm tra mở một thẻ mỗi camera trên Chrome. Demo dùng mốc tương đối của đoạn trích vì chưa xác minh múi giờ nguồn.

Còn mở độ chính xác tổng thể, recall, hành vi trên clip dài và khả năng phát hiện thay đổi ngoại hình ngắn. Xem [cách chạy trên macOS và Windows](setup.md).

Launcher Mac theo yêu cầu người dùng: `./scripts/demo.sh start|stop|status`. [Kiểm chứng](demo-launcher-verification-20261210.md) đạt 170 test; vòng GCP thật start/status/start lặp/stop đạt, app chạy nền sau khi CLI trả về và VM cuối TERMINATED. Stop drain camera/upload trước teardown; timeout giữ dịch vụ để retry. [Hướng dẫn](live-startup.md).

Partner chạy hoàn toàn local có [hướng dẫn Windows/macOS/Linux riêng](partner-local-setup.md), gồm upload và backend camera cùng máy. [Rà soát source/fixture](partner-local-verification-20261210.md) đạt 173 test sau sửa Windows test collection và image test dependencies; chưa nghiệm thu hardware/native Windows/Linux, không cài hoặc tải model trên Mac chủ dự án.
