# Launcher Mac · Kiểm chứng 10/12/2026

[Hướng dẫn hai lệnh](live-startup.md) · [Spec LIVE-22/23](specs/004-live-camera-demo.md#7-launcher-mac-theo-lệnh-người-dùng)

## Thay đổi

`scripts/demo.sh start|stop|status` điều phối VM hiện tại, backend live, tunnel và app bằng Python stdlib. Source cloud đã triển khai được dùng lại; không đóng gói hoặc tự chép source/dữ liệu. Start tạo process chạy nền, log riêng và mở Chrome nếu có; không cần giữ ba terminal. State mode 0600 ghi identity process, VM ID và token điều khiển.

Stop đặt drain flag có auth trong app local. UI dùng stop hiện có để nhả camera và gửi blob cuối trước finalize. ASGI ingress đếm cả request upload còn đang truyền body, cho request đã nhận trước drain hoàn tất, từ chối ingest mới và tiếp tục nhận chunk/stop cuối. Chỉ khi media/spool và worker đã hoàn tất mới dừng process, tunnel và VM. Drain timeout giữ dịch vụ/state để retry. Không sửa/xóa media hoặc DB khi bật/tắt.

Rollback journal ghi trước lệnh có thể tạo tài nguyên, gồm VM và remote backend RPC. Mất phản hồi RPC vẫn thử dọn backend đúng run; không kill process khác nếu PID/identity không còn xác minh được. VM đã chạy trước startup được giữ khi startup lỗi; trạng thái cleanup được giữ nếu không xác nhận được tài nguyên đã dừng. Normal stop theo yêu cầu người dùng tắt cả VM đã ghi trong run.

## Kiểm thử offline

QA độc lập chạy full suite **170 passed in 6,24s**, gồm 23 ca launcher/runtime. `py_compile`, shell help, JavaScript syntax và `git diff --check` đạt. Một hồi quy quan trọng được phát hiện khi review: đếm upload trong endpoint là quá muộn vì FastAPI đã nhận multipart trước đó; ASGI lease và test streamed-body hai phần bắt đúng ranh giới này.

Các ca khác gồm: start lặp không tạo thêm tiến trình; cổng bị chiếm chặn trước GCP; auth/identity; blob cuối và stop được phép trong drain; pending upload/spool ngăn ready; stop timeout không teardown; RPC mất phản hồi vẫn có journal; không xác minh được `/proc` thì giữ state; rollback VM lỗi không được xóa state. Không dùng footage/model thật trong test suite.

Source chưa commit trên HEAD `79bf514`. Fingerprint 8 file (tên tương đối + NUL + nội dung + NUL, sắp theo tên): `7dbbdbd3372d2f110b9ba76bac026cdb3e90432ee32acb73406ffb41688eb38d`.
Các file: `scripts/demo.sh`, `scripts/demo.py`, `footage_search/demo_runtime.py`, `footage_search/app.py`, `footage_search/live/local.py`, `footage_search/static/app.js`, `tests/test_demo_control.py`, `tests/test_demo_runtime.py`.

Lượt thử VM thật đầu tiên đã phát hiện probe SSH timeout 35 giây bị coi là lỗi khởi động ngay. Launcher đã thu hồi VM về TERMINATED, xóa state sau xác nhận và không còn SSH/IAP orphan. Đã sửa retry probe trong thời hạn khởi động, in lỗi trước rollback, và quản lý process group của gcloud để timeout không để lại tiến trình con; hai regression mới đã qua suite.

## Smoke trên VPS thật

Lượt sau sửa chạy đúng các lệnh launcher với `--no-browser`, kho local tạm và `DEMO_REMOTE_LIVE_ROOT=/dev/shm/footage-demo-launcher-smoke-20261210`. Không mở camera hoặc gọi inference. VM trước thử là TERMINATED, cổng local không có dịch vụ đang sử dụng. TRO-1 và kho upload thật không nằm trong phạm vi thử.

- **Start đạt:** bật VM, đợi SSH (có retry lỗi 255 trong lúc boot), tunnel hai cổng, preflight local/Qwen, backend protocol 2 đúng runtime và app authenticated readiness. Lệnh trả 0; app/cloud vẫn khỏe sau khi lệnh trả về, danh mục thử trống/available. Không cần giữ terminal.
- **Status đạt:** báo VM RUNNING, app/tunnel đúng identity và cổng 8765/11435/18771 do process group tương ứng sở hữu; drain ready, không có upload/live đang chạy.
- **Start lặp đạt:** gọi từ shell mới chỉ đặt state-dir; giữ runtime ID và PID app/tunnel cũ, không tạo thêm tiến trình.
- **Stop đạt:** gọi từ shell mới chỉ đặt state-dir; prepare-stop ready, đóng app/tunnel rồi tắt VM. Lệnh trả 0, đọc GCP độc lập trả **TERMINATED**, lsof không còn cổng 8765/11435/18771 lắng nghe. State xóa sau xác nhận. Stop/status lặp không có run báo đúng trạng thái và không tự bật VM.
- Sau vòng GCP chỉ thêm cleanup Ctrl+C trong runner; branch ngắt có regression fake process group, normal runner được thử lại bằng subprocess Python thật. Không chạy thêm vòng GCP vì đường thành công giữ nguyên.

Đã dọn kho/log/state thử trên Mac. Cloud runtime thử đặt trong `/dev/shm` của VM; không tạo video. Main cloud runtime không được dùng cho lượt thử; spool TRO-1 local vẫn được giữ. Backend source đã triển khai từ trước được dùng lại, không có đồng bộ source tự động.

## Giới hạn

Lượt thật xác nhận lifecycle hạ tầng với kho trống. Tự dừng camera/flush blob cuối được Chrome camera giả lập xác minh; request upload đang truyền và media finalize được fixture ASGI kiểm tra. Đây không phải lượt đo lại cảnh 60 người hay độ chính xác tìm kiếm. Nếu tab camera đã đóng hoặc mạng hỏng khiến drain không hoàn tất, script báo lỗi và giữ tài nguyên/state; khôi phục kết nối hoặc hoàn tất thu trước khi retry. Giữ state để không mất identity tài nguyên đang quản lý.
