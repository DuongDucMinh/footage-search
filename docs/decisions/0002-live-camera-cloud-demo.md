# ADR 0002 · Live camera trong cùng ứng dụng, dữ liệu live trên VPS

Ngày: 09/12/2026. Trạng thái: áp dụng cho demo. [Spec 004](../specs/004-live-camera-demo.md).

## Bối cảnh

Người dùng cần quay webcam trong lớp, tra cứu ngoại hình trong lúc thu và giữ video/bằng chứng trên cloud. Cần giữ luồng upload hiện tại để tiếp tục demo nếu live chưa ổn định. Người dùng xác nhận hai chế độ nằm trong cùng ứng dụng và ưu tiên tận dụng VPS Qwen hiện có.

## Quyết định

- App local giữ một giao diện, hai nguồn đầu vào; upload giữ schema và vòng publish hiện có.
- Kho video sở hữu cả hành động nạp file và thu trực tiếp, giữ phiên đã thu thành video trong danh mục. Tra cứu dùng lựa chọn nguồn độc lập (upload, live hoặc cả hai), cùng bộ lọc và bộ điều kiện; không gắn phạm vi tìm kiếm vào cách đang nhập video.
- Webcam, FFmpeg và detector/tracker ở Mac; backend live, Qwen, SQLite/FTS và media lâu dài trên VPS.
- Stream nén được chia thành segment đã đóng, nhận ACK cloud sau khi ghi bền; Mac giữ raw spool giới hạn để phục hồi phần media chưa ACK.
- Frame phân tích được lấy mẫu; chọn crop theo rate và công bằng trước encode/upload, không caption mọi người ở mọi frame.
- Watermark publication khác watermark media; query dùng snapshot/version chốt trước model parse và verification.
- Lỗi live dự kiến được xử lý trong module/tác vụ live; có thể tắt live và dùng upload. Không cam kết chống crash toàn app hoặc sự cố Mac/Qwen/VPS dùng chung.

## Hệ quả và đánh đổi

Tái sử dụng logic search và hạ tầng giảm số thành phần cần vận hành. Tách cloud data khỏi upload local tránh migration kho cũ. Đổi lại, hai chế độ vẫn tranh tài nguyên máy/model và live cần mạng; giảm sample/caption rate gây thiếu phủ phải hiển thị rõ. SQLite chỉ mở trên filesystem VPS, không mount DB qua mạng.

VPS đang dùng boot disk có autoDelete theo vòng đời VM, nên không xóa VM để kết thúc demo. Dữ liệu cloud chỉ xóa chủ động ở mức phiên; nếu cần lưu độc lập với VM hoặc tăng dung lượng sẽ xem lại phương án data disk/object storage cùng chi phí. Live chưa được coi là camera production hoặc bảo đảm tìm đủ 60 người.

## Kiểm chứng và điều kiện xem lại

[Báo cáo kiểm chứng](../live-camera-verification-20261209.md) giữ kết quả fixture, browser và VPS tách biệt. Đánh giá lại budget, độ phân giải và hạ tầng khi có phép đo cảnh lớp/15 phút, hoặc yêu cầu nhiều camera, multi-user, tìm xuyên kho hay backup không phụ thuộc VPS.
