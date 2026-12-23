# Tự khởi động demo live trên Mac và VPS

Hướng dẫn này chỉ khởi động khi người dùng tự chạy lệnh. Trạng thái VM, app và tunnel có thể thay đổi sau mỗi phiên; chạy `./scripts/demo.sh status` trước khi thao tác. Không có cơ chế tự bật dịch vụ ngoài lệnh của người dùng. Kho upload local và dữ liệu live được giữ theo cấu hình đang dùng.

**Partner không dùng VPS:** xem [hướng dẫn local cho Windows/macOS/Linux](partner-local-setup.md). Launcher trong tài liệu này gắn với VM của chủ dự án; không dùng nó để chạy local trên máy partner.

## Bật/tắt bằng một lệnh trên Mac

Tại thư mục repository, sau khi đã cài môi trường và đăng nhập gcloud như trước:

```sh
./scripts/demo.sh start
```

Lệnh lần lượt bật VM nếu cần, đợi SSH/Ollama, chạy backend live, mở tunnel hai cổng, chạy preflight rồi app Mac và mở [trang giới thiệu](http://127.0.0.1:8765/). Từ đây chọn **Kho video** để nạp hoặc thu, hoặc **Bắt đầu tra cứu** để tìm trong kho. Các process chạy nền có log riêng; terminal trả lại sau khi app sẵn sàng. Lần bật VM có thể mất vài phút; chờ thông báo sẵn sàng rồi mới đóng terminal. Sau đó có thể dùng lệnh stop từ terminal khác. Chạy start lần nữa khi phiên đang khỏe sẽ dùng lại phiên đó.

Khi dùng xong:

```sh
./scripts/demo.sh stop
```

Lệnh gửi yêu cầu dừng camera tới trang đang mở, đợi browser gửi blob cuối, media được ACK và các clip upload đang xử lý hoàn tất, rồi dừng app/tunnel và tắt VM. Giữ trang camera mở tới khi lệnh hoàn tất. Nếu hết thời hạn chờ, lệnh báo phần còn chờ và giữ dịch vụ/state để chạy lại stop sau khi xử lý lỗi; không báo đã tắt khi còn dữ liệu chưa hoàn tất. Video/DB/spool được giữ. Mặc định chờ drain 180 giây; có thể dùng `./scripts/demo.sh stop --timeout 600` để chờ tối đa 600 giây cho phần xử lý. Việc GCP tắt VM có thời hạn riêng, tối đa 360 giây.

**Stop tắt cả VM đã ghi trong phiên, kể cả VM đã RUNNING trước start.** Nếu start lỗi, rollback chỉ thu hồi tài nguyên vừa tạo và giữ VM đã chạy từ trước. Khi không có state quản lý, stop không tự đoán PID hoặc VM để tắt; dịch vụ được mở thủ công dùng cách dừng thủ công bên dưới.

Kiểm tra trạng thái:

```sh
./scripts/demo.sh status
```

Log app/tunnel và state nằm trong `data/demo-control/`, được Git ignore. Log backend ở `<LIVE_ROOT cloud>/demo-control/backend.log` trên VPS. State chứa token điều khiển và identity process; giữ nguyên để lệnh stop biết đúng phiên cần dừng. Nếu một cổng đang do app/tunnel khác chiếm, launcher báo lỗi để bạn xử lý trước khi bắt đầu, không kill theo tên process.

Nếu app local bị đóng hoặc được khởi động thủ công trong khi state của launcher còn tồn tại, hãy đợi upload/worker kết thúc, đóng app ở terminal của nó bằng `Ctrl+C`, rồi chạy lại `./scripts/demo.sh start`. Launcher kiểm tra VM, tunnel và backend của phiên cũ rồi chỉ tạo lại app local với cấu hình phiên đó; nó không tạo tunnel/VM mới. Nếu cổng 8765 còn bị app khác chiếm, lệnh sẽ từ chối và giữ nguyên state để bạn đóng đúng app trước. Sau khi app được phục hồi, dùng `./scripts/demo.sh stop` như thường lệ để drain và tắt đúng tài nguyên.

## Chạy thủ công khi cần chẩn đoán

Nếu chỉ dùng upload, cách chạy cũ với tunnel Ollama 11435 vẫn dùng được. Để dùng cả upload và live, mở ba terminal theo thứ tự dưới đây. Source trên VPS đã đồng bộ ở pilot; không cần đóng gói/chép lại mã mỗi lần chạy.

## 1. Terminal Mac thứ nhất: bật VM, SSH và chạy backend live

Trên Mac, mở terminal tại thư mục gốc repository. Kiểm tra trạng thái:

```sh
gcloud compute instances describe footage-ollama \
  --project=project-81161ad2-4ad2-43bd-8b1 --zone=asia-southeast1-c \
  --format='value(status)'
```

Nếu `TERMINATED`, người dùng chủ động bật:

```sh
gcloud compute instances start footage-ollama \
  --project=project-81161ad2-4ad2-43bd-8b1 --zone=asia-southeast1-c
```

Mở shell VPS:

```sh
gcloud compute ssh footage-ollama \
  --project=project-81161ad2-4ad2-43bd-8b1 --zone=asia-southeast1-c \
  --tunnel-through-iap
```

Trong shell **VPS** vừa mở, giữ terminal này cho backend:

```sh
cd ~/footage-live/app
curl -f http://127.0.0.1:11434/api/tags
LIVE_ROLE=cloud \
LIVE_ROOT="$HOME/footage-live/runtime" \
FOOTAGE_ROOT="$HOME/footage-live/upload-placeholder" \
FOOTAGE_OLLAMA_URL=http://127.0.0.1:11434 \
~/footage-live/venv/bin/python -m uvicorn footage_search.app:app \
  --host 127.0.0.1 --port 8771
```

Giữ terminal này mở khi backend báo đang chạy cổng 8771. Môi trường `~/footage-live/venv` đã được cài ở lượt triển khai trước. Không xóa `~/footage-live/runtime`, vì đó là video/DB cloud của người dùng. Không restart Ollama nếu `/api/tags` đang phản hồi. Nếu cổng 8771 đang được dùng, kiểm tra tiến trình hiện có trước khi mở thêm hoặc cập nhật source, không kill theo tên chung. Nếu SSH chưa vào được ngay sau khi bật VM, đợi 30–60 giây rồi thử lại lệnh SSH.

## 2. Mở tunnel trong terminal Mac thứ hai

Từ Mac:

```sh
gcloud compute ssh footage-ollama \
  --project=project-81161ad2-4ad2-43bd-8b1 --zone=asia-southeast1-c \
  --tunnel-through-iap -- -N -o ExitOnForwardFailure=yes \
  -o ServerAliveInterval=30 -o ServerAliveCountMax=3 \
  -L 127.0.0.1:11435:127.0.0.1:11434 \
  -L 127.0.0.1:18771:127.0.0.1:8771
```

Giữ terminal mở. Nếu đã có forward 11435, tái sử dụng và chỉ thêm forward 18771. `ServerAlive` giúp phiên SSH phát hiện kết nối chết; không tự bật VM hoặc tự restart dịch vụ. Khi máy ngủ/đổi mạng hoặc tunnel báo lỗi, kiểm tra VM và mở lại tunnel thủ công.

## 3. Kiểm tra và mở app trong terminal Mac thứ ba

Tại thư mục repository:

```sh
export FOOTAGE_OLLAMA_URL=http://127.0.0.1:11435
export LIVE_BACKEND_URL=http://127.0.0.1:18771
export LIVE_ROLE=local
export FOOTAGE_ROOT="$PWD/data/local"
export LIVE_ROOT="$PWD/data/live-demo"
.venv/bin/python scripts/check-local.py && \
  .venv/bin/python scripts/check-live.py
```

Cả Live backend và Qwen/Ollama phải báo `OK` trước khi thử toàn bộ luồng. Lệnh này chỉ đọc health/config và danh sách model, không mở webcam, không gọi inference, không bật dịch vụ. Nếu có token tự cấu hình, đặt cùng `LIVE_BACKEND_TOKEN` ở backend VPS và terminal Mac; không ghi token vào Git.

Sau đó:

```sh
.venv/bin/python -m uvicorn footage_search.app:app --host 127.0.0.1 --port 8765
```

Mở [Kho video](http://127.0.0.1:8765/#kho-video). Chọn **Nạp video có sẵn** hoặc **Thu trực tiếp**. Chỉ bấm thu mới xin quyền camera. Có thể chuyển sang Tra cứu trong khi camera tiếp tục thu; chọn một nguồn hoặc cả hai bằng checkbox. Phiên kết thúc vẫn nằm trong Kho video để xem và tìm sau này.

## 4. Xử lý lỗi theo thành phần

| Hiện tượng | Kiểm tra tiếp |
| --- | --- |
| Chưa đặt LIVE_BACKEND_URL | Đặt biến ở đúng terminal chạy app; không cần cấu hình live nếu chỉ dùng upload |
| Cổng chưa lắng nghe | Kiểm tra tunnel 18771/11435 và backend 8771 trên VPS |
| Kết nối hết thời gian chờ | Kiểm tra VM còn RUNNING, Wi-Fi và phiên SSH; mở lại tunnel đã chết |
| Backend cần cập nhật/thiếu API | Đồng bộ source mới ở mục 6 và chạy đúng profile cloud; không trỏ URL live về app local 8765 |
| Ollama chưa có tag model | Kiểm tra model trên VPS theo setup; không tự cài model mới trên Mac |
| Chỉ cloud/live mất kết nối | Có thể xem kho upload và tìm nguồn upload nếu Qwen vẫn hoạt động; tìm cả hai sẽ báo thiếu phần live |
| Cả Qwen và cloud đều không truy cập được | Kiểm tra tunnel/VM trước; không suy ra upload có thể tìm offline chỉ vì clip đã lập chỉ mục |

## 5. Dừng theo thứ tự

1. Trong Kho video bấm **Dừng thu**, đợi phần đã nhận hoàn tất hoặc ghi trạng thái partial nếu mạng lỗi. Không bỏ/xóa spool chưa ACK.
2. `Ctrl+C` terminal 3 để dừng app Mac, terminal 1 để dừng backend VPS, rồi terminal 2 để đóng tunnel.
3. Ở terminal 2 lúc này vẫn là shell **Mac**, khi không ai còn dùng VM, chạy:

```sh
gcloud compute instances stop footage-ollama \
  --project=project-81161ad2-4ad2-43bd-8b1 --zone=asia-southeast1-c
```

Dừng VM không đồng nghĩa xóa video. Không xóa VM/boot disk để kết thúc demo; boot disk hiện có `autoDelete` khi xóa VM. Chỉ xóa phiên trong Kho video khi muốn bỏ dữ liệu của chính phiên đó.

## 6. Chỉ đồng bộ source khi mã backend thay đổi

Không cần bước này cho lần chạy ngay sau pilot 10/12. Khi có bản mã mới, dừng backend trước, rồi tại thư mục repository trên Mac:

```sh
COPYFILE_DISABLE=1 tar --no-xattrs --exclude='__pycache__' \
  -czf /tmp/footage-live-source.tar.gz pyproject.toml footage_search
gcloud compute scp /tmp/footage-live-source.tar.gz \
  footage-ollama:~/footage-live-source.tar.gz \
  --project=project-81161ad2-4ad2-43bd-8b1 --zone=asia-southeast1-c \
  --tunnel-through-iap
```

Trong shell VPS, trước lệnh chạy backend ở bước 1:

```sh
tar -xzf ~/footage-live-source.tar.gz -C ~/footage-live/app
```

Chỉ đóng gói source, không gửi kho video/DB local hoặc credentials. Việc đồng bộ source không xóa dữ liệu `~/footage-live/runtime`.
