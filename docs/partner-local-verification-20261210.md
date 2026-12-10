# Khả năng chạy local của partner · Rà soát 10/12/2026

[Hướng dẫn Windows/macOS/Linux](partner-local-setup.md) · [Spec](specs/004-live-camera-demo.md)

## Kết luận và phạm vi

Source hỗ trợ hai cách chạy trên máy partner: upload/tra cứu với Ollama local; và thêm camera bằng backend live cùng máy, kết nối loopback. Không có phụ thuộc GCP, SSH hoặc VM trong đường chạy app này. Tên profile `cloud` là vai trò API lưu/lập chỉ mục live, không buộc host nằm trên cloud.

Đây là kết luận từ source, manifest và fixture trong môi trường có sẵn. Không cài mới môi trường, tải model/weights, bật VPS/Ollama, chạy detector/model/camera thật, dựng Windows/WSL/container hoặc cài lại máy chủ dự án như máy partner. Các lệnh cài đặt trong hướng dẫn là để partner tự chạy khi máy của họ thiếu dependency.

## Những điểm đã đối chiếu

| Nơi sở hữu | Kết quả |
| --- | --- |
| `pyproject.toml` | Package ứng dụng là `footage_search*`; launcher `scripts/demo.py` nằm ngoài package. Vision được cài qua extra `vision`; base app không nhập GCP CLI |
| `footage_search/models.py`, `live/model.py` | URL Ollama mặc định 11434 hoặc cấu hình environment; không hardcode model phải ở VPS/tunnel |
| `app.py` | Không có `LIVE_BACKEND_URL` vẫn tạo app, mở worker upload và mount API/file UI; live báo chưa cấu hình. Profile cloud chỉ gắn API/store/scheduler, không khởi động worker upload |
| `demo_runtime.py` | API điều khiển opt-in, dùng primitive chuẩn Python; không nhập `fcntl`/`killpg` của launcher. Chạy thủ công không cần token hay launcher |
| `live/local.py`, `media.py`, `store.py` | Transport URL có thể là localhost; FFmpeg dùng argv list, đường dẫn Path; file đóng trước atomic replace; directory fsync best-effort. Không có ràng buộc `/proc`/SSH trong app |
| `.github/workflows/ci.yml` | Matrix macOS/Windows/Ubuntu, Python 3.11, cài `.[test]`; cấu hình này là ý định CI, chưa phải kết quả native của revision mới |

## Hai lỗi tích hợp đã sửa

1. **Thu thập test trên Windows:** `test_demo_control.py` nhập launcher có `fcntl` trước kiểm tra nền tảng, làm cả pytest có thể lỗi collection trên Windows. Launcher giờ import-safe khi không có `fcntl`, CLI từ chối nền tảng ngoài macOS trước state/GCP; module test launcher được skip trên Windows trước import. App local không cần launcher này. Có regression cho guard không gọi controller ngoài nền tảng hỗ trợ.
2. **Dependency của fixture live trong CI:** test pipeline/partner sử dụng `numpy` và `cv2` nhưng extra `test` chưa khai báo, trong khi CI chỉ cài `.[test]`. Đã khai báo trực tiếp `numpy>=1.23.5,<3`, `opencv-python>=4.6,<5`. Không thêm headless song song hoặc bắt cài Torch chỉ để chạy fixture; không chạy install để thay environment của chủ dự án.

## Bằng chứng fixture

QA chạy full suite trên source sau sửa: **173 passed in 5,80s** bằng `.venv` có sẵn. Các suite trước đã có bằng chứng upload/search/media, thời gian/scope, caption và live snapshot. Bổ sung `tests/test_partner_local.py`:

- **Upload không backend live:** bỏ `LIVE_BACKEND_URL`; API config báo live disabled; upload dữ liệu giả lập trả 202/queued, tệp nằm đúng kho tạm. Không có network/model call.
- **Camera với hai profile cùng máy:** hai FastAPI TestClient độc lập, `LIVE_ROLE=cloud` và `local`, URL cấu hình `127.0.0.1:8771`, roots tách biệt. Fake detector/caption và segmenter nhận ảnh/byte tổng hợp. Kiểm tra ACK raw local khác ACK segment backend; stop flush, media/publication watermark tới 2.000 ms, spool 0; phiên còn trong catalog và tìm theo 3 đặc điểm trả evidence đúng nguồn/segment. Không mở socket hoặc dùng weights.

Fixture segment này là byte tổng hợp, không chứng minh playback native. Playback/FFmpeg đã có suite synthetic media riêng. `stopped_partial` được phép khi phân tích lấy mẫu; fixture vẫn bắt buộc đủ watermark/media, không suy từ status partial thành đã mất video.

## Hướng dẫn và giao mã

Đã tách [partner-local-setup.md](partner-local-setup.md), đặt đường dẫn nổi bật ở README/setup và phân biệt với hướng dẫn VPS. PowerShell dùng đường dẫn venv Windows, `curl.exe`, `$env:...`, kiểm tra `$LASTEXITCODE`; không dùng `&&` vốn không có trên PowerShell 5.1. macOS/Linux dùng shell POSIX và `.venv/bin/python`. Backend 8771 và app 8765 có roots khác nhau; model local 11434, không cần 11435/18771 của tunnel chủ dự án. Dữ liệu live của partner nằm trên ổ partner.

Kiểm tra tài liệu: link nội bộ hợp lệ, 35 khối shell được parse bằng `sh -n` mà không thực thi. PowerShell được review cú pháp, không có `pwsh` trên máy này để chạy parser/native. `git diff --check` đạt.

Working tree chưa commit trên HEAD `79bf514`, gồm cả thay đổi từ các lượt trước. Partner phải nhận bản source đã bao gồm tính năng và bản sửa này qua commit được phát hành hoặc gói source; không khẳng định clone GitHub hiện tại sẽ có mọi thay đổi chưa push.

## Giới hạn cần giữ khi bàn giao

Không chạy trên Windows/Linux native trong lượt này, không xác nhận wheel/driver/RAM/VRAM trên từng máy và không benchmark tốc độ bằng L4. Preflight ở máy partner kiểm tra cài đặt thực, model tags, FFmpeg, SQLite và detector device. Các phiên bản OS/phần mềm trong hướng dẫn dẫn nguồn chính thức; nếu dependency hoặc hardware của máy không đáp ứng thì cần xử lý lỗi môi trường đó. Không có cơ sở bảo đảm mọi laptop đều xử lý realtime lớp 60 người.
