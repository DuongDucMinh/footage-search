# Chạy hoàn toàn local cho các thành viên nhóm

Dành cho Windows PowerShell và macOS/Linux Terminal. Qwen/Ollama, YOLO, ứng dụng, video và dữ liệu tra cứu đều nằm trên máy của người chạy. Không cần VPS, Google Cloud CLI hoặc SSH tunnel. `scripts/demo.sh` là launcher riêng cho Mac/VPS của chủ dự án; partner dùng các lệnh trong tài liệu này.

| Chế độ | Tiến trình cần chạy | Dữ liệu |
| --- | --- | --- |
| Nạp file và tra cứu | Ollama + app cổng 8765 | `data/local` |
| Thêm camera trực tiếp | Ollama + backend live cổng 8771 + app cổng 8765 | Upload: `data/local`; live: `data/live-local/backend`; spool: `data/live-local/spool` |

`LIVE_ROLE=cloud` bên dưới chỉ là **tên profile backend**. Chạy profile đó trên localhost vẫn là local, không tạo tài khoản hay kết nối cloud. Tính năng, snapshot và bằng chứng dùng cùng mã nguồn; tốc độ phụ thuộc CPU/GPU/RAM của từng máy, không có cam kết ngang VPS L4 hoặc lớp 60 người. Chọn Chrome cho demo camera.

## 1. Nhận đúng mã nguồn

Nhận ZIP source của nhóm hoặc clone repository rồi checkout bản có tính năng live. Nếu dùng clone, cài [Git](https://git-scm.com/downloads) khi máy chưa có; nhận ZIP thì không cần Git:

```sh
git clone https://github.com/DuongDucMinh/footage-search.git
cd footage-search
```

Chạy mọi lệnh dự án tại thư mục chứa `pyproject.toml`. Với ZIP, mở terminal ở thư mục đó. Không chép `.venv` từ máy khác; môi trường Python và weights phải phù hợp máy của người chạy. Nếu đã có môi trường/model hoạt động, bỏ qua các bước cài/tải tương ứng.

**Kiểm tra revision:** clone/pull một revision cũ không tự có tính năng mới. Dùng revision nhóm chia sẻ có `footage_search/live/`, `footage_search/demo_runtime.py` và hướng dẫn này. Không cần nhận kho riêng, model cache hay credentials của chủ dự án.

## 2. Chuẩn bị phần mềm, chỉ làm lần đầu

Dùng Python 3.11 qua `uv` và hệ điều hành 64-bit có wheel PyTorch/OpenCV tương thích. Tài liệu Ollama hiện yêu cầu Windows 10 22H2 trở lên hoặc macOS 14 trở lên; Linux dùng bản cài dành cho kiến trúc của máy. Mac Apple Silicon dùng được MPS cho detector; các nền tảng khác mặc định detector CPU. [Ollama Windows](https://docs.ollama.com/windows) · [macOS](https://docs.ollama.com/macos) · [Linux](https://docs.ollama.com/linux) · [PyTorch](https://pytorch.org/get-started/locally/).

### Windows · PowerShell

Cài `uv` theo [hướng dẫn chính thức](https://docs.astral.sh/uv/getting-started/installation/):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Cài [Ollama cho Windows](https://ollama.com/download/windows) bằng installer, mở Ollama từ Start menu, rồi mở PowerShell mới để nhận PATH. Dùng PowerShell 5.1 hoặc 7; các lệnh dưới không yêu cầu activate venv hay toán tử `&&` của PowerShell 7.

### macOS/Linux · Terminal

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Mở terminal mới sau khi cài để nhận PATH. Trên macOS, cài [Ollama](https://ollama.com/download/mac) vào Applications rồi mở:

```sh
open -a Ollama
```

Trên Linux, cài theo [Ollama Linux](https://docs.ollama.com/linux):

```sh
curl -fsSL https://ollama.com/install.sh | sh
```

Nếu đã có service Ollama chạy, dùng service đó. Nếu chưa có service, mở một terminal riêng chạy `ollama serve` và giữ mở. Không chạy thêm `ollama serve` khi cổng 11434 đã có Ollama.

### Kiểm tra Ollama và lấy model lần đầu

Windows PowerShell:

```powershell
$env:OLLAMA_HOST = "http://127.0.0.1:11434"
Invoke-RestMethod http://127.0.0.1:11434/api/tags
ollama list
```

macOS/Linux:

```sh
export OLLAMA_HOST=http://127.0.0.1:11434
curl -f http://127.0.0.1:11434/api/tags
ollama list
```

Nếu chưa có đúng tag, chạy trên **máy partner đang cài**, một lần:

```sh
ollama pull qwen3-vl:2b-instruct
```

[Tag dùng trong dự án](https://ollama.com/library/qwen3-vl:2b-instruct). Không cần tài khoản/API key cloud cho đường API local này. Giữ model trong cache cho các lần chạy sau; không cần pull lại mỗi lần mở app.

## 3. Cài package và detector, chỉ làm lần đầu

Nếu `.venv` đã tồn tại và hoạt động thì giữ nguyên, không chạy lại lệnh tạo venv.

Windows PowerShell, tại thư mục repository:

```powershell
uv venv --python 3.11
uv pip install --python .venv\Scripts\python.exe -e ".[vision,test]"
New-Item -ItemType Directory -Force models | Out-Null
if (!(Test-Path models\yolo11n.pt)) {
    curl.exe -fL -o models\yolo11n.pt https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt
}
```

macOS/Linux:

```sh
uv venv --python 3.11
uv pip install --python .venv/bin/python -e ".[vision,test]"
mkdir -p models
if [ ! -f models/yolo11n.pt ]; then
  curl -fL -o models/yolo11n.pt https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt
fi
```

Dừng ở bước có lỗi cài đặt để xử lý rồi mới chạy tiếp. Package `imageio-ffmpeg` cung cấp FFmpeg trên nền tảng có wheel tương ứng. Luồng BM25 dưới đây không cần extra `retrieval` hoặc E5. Không cần Node.js hoặc npm để chạy giao diện.

## 4. Mỗi lần dùng: nạp file và tra cứu

Mở Ollama/service như phần 2. Sau đó mở một terminal dự án và chạy khối phù hợp. Các biến môi trường chỉ đặt trong terminal đó.

### Windows · PowerShell

```powershell
Remove-Item Env:LIVE_BACKEND_URL, Env:LIVE_BACKEND_TOKEN, Env:FOOTAGE_DEMO_ID, Env:FOOTAGE_DEMO_TOKEN -ErrorAction SilentlyContinue
$env:LIVE_ROLE = "local"
$env:FOOTAGE_ROOT = Join-Path (Get-Location) "data/local"
$env:FOOTAGE_OLLAMA_URL = "http://127.0.0.1:11434"
$env:FOOTAGE_MODEL = "qwen3-vl:2b-instruct"
$env:FOOTAGE_TEXT_MODEL = "qwen3-vl:2b-instruct"
$env:FOOTAGE_SEARCH_METHOD = "bm25"

.\.venv\Scripts\python.exe scripts/check-local.py
if ($LASTEXITCODE -ne 0) { throw "Preflight lỗi; sửa các dòng ERROR trước khi mở app." }
.\.venv\Scripts\python.exe -m uvicorn footage_search.app:app --host 127.0.0.1 --port 8765
```

### macOS/Linux · Terminal

```sh
unset LIVE_BACKEND_URL LIVE_BACKEND_TOKEN FOOTAGE_DEMO_ID FOOTAGE_DEMO_TOKEN
export LIVE_ROLE=local
export FOOTAGE_ROOT="$PWD/data/local"
export FOOTAGE_OLLAMA_URL=http://127.0.0.1:11434
export FOOTAGE_MODEL=qwen3-vl:2b-instruct
export FOOTAGE_TEXT_MODEL=qwen3-vl:2b-instruct
export FOOTAGE_SEARCH_METHOD=bm25

.venv/bin/python scripts/check-local.py && \
  .venv/bin/python -m uvicorn footage_search.app:app --host 127.0.0.1 --port 8765
```

Mở [Kho video](http://127.0.0.1:8765/#kho-video), chọn **Nạp video có sẵn**, nạp clip và đợi **Sẵn sàng**. Sang Tra cứu, chọn **Video đã nạp**, bỏ chọn **Video thu trực tiếp** nếu chưa bật backend ở phần 5. Tìm đặc điểm rồi mở ảnh/video bằng chứng. [Video demo và metadata](setup.md#nạp-bộ-7-video-demo-cho-nhóm).

Camera chưa được cấu hình ở chế độ này là bình thường; không chạy `check-live.py` như điều kiện bắt buộc cho upload. `check-local.py` chỉ kiểm tra môi trường/tags model, không tải model hoặc tự gọi inference.

## 5. Tùy chọn: camera trực tiếp cũng chạy hoàn toàn local

Ollama vẫn ở 11434. Dùng **hai terminal Python riêng** trên cùng máy: backend 8771 và app 8765. Dừng app của phần 4 trước khi mở app mới để tránh chiếm cổng 8765. Đặt biến riêng trong từng terminal; environment không tự truyền từ terminal này sang terminal kia.

### Terminal A · Backend live trên máy partner

Windows PowerShell, tại thư mục repository:

```powershell
Remove-Item Env:LIVE_BACKEND_URL, Env:LIVE_BACKEND_TOKEN, Env:FOOTAGE_DEMO_ID, Env:FOOTAGE_DEMO_TOKEN -ErrorAction SilentlyContinue
$env:LIVE_ROLE = "cloud"
$env:LIVE_ROOT = Join-Path (Get-Location) "data/live-local/backend"
$env:FOOTAGE_ROOT = Join-Path (Get-Location) "data/live-local/backend-upload-placeholder"
$env:FOOTAGE_OLLAMA_URL = "http://127.0.0.1:11434"
$env:FOOTAGE_MODEL = "qwen3-vl:2b-instruct"
$env:FOOTAGE_TEXT_MODEL = "qwen3-vl:2b-instruct"
$env:FOOTAGE_SEARCH_METHOD = "bm25"
.\.venv\Scripts\python.exe -m uvicorn footage_search.app:app --host 127.0.0.1 --port 8771
```

macOS/Linux:

```sh
unset LIVE_BACKEND_URL LIVE_BACKEND_TOKEN FOOTAGE_DEMO_ID FOOTAGE_DEMO_TOKEN
export LIVE_ROLE=cloud
export LIVE_ROOT="$PWD/data/live-local/backend"
export FOOTAGE_ROOT="$PWD/data/live-local/backend-upload-placeholder"
export FOOTAGE_OLLAMA_URL=http://127.0.0.1:11434
export FOOTAGE_MODEL=qwen3-vl:2b-instruct
export FOOTAGE_TEXT_MODEL=qwen3-vl:2b-instruct
export FOOTAGE_SEARCH_METHOD=bm25
.venv/bin/python -m uvicorn footage_search.app:app --host 127.0.0.1 --port 8771
```

Giữ Terminal A mở khi Uvicorn báo cổng 8771. Profile này không chạy worker upload; `backend-upload-placeholder` không phải kho video đã nạp.

### Terminal B · App với cả upload và camera

Windows PowerShell, tại cùng thư mục repository:

```powershell
Remove-Item Env:LIVE_BACKEND_TOKEN, Env:FOOTAGE_DEMO_ID, Env:FOOTAGE_DEMO_TOKEN -ErrorAction SilentlyContinue
$env:LIVE_ROLE = "local"
$env:FOOTAGE_ROOT = Join-Path (Get-Location) "data/local"
$env:LIVE_ROOT = Join-Path (Get-Location) "data/live-local"
$env:LIVE_BACKEND_URL = "http://127.0.0.1:8771"
$env:FOOTAGE_OLLAMA_URL = "http://127.0.0.1:11434"
$env:FOOTAGE_MODEL = "qwen3-vl:2b-instruct"
$env:FOOTAGE_TEXT_MODEL = "qwen3-vl:2b-instruct"
$env:FOOTAGE_SEARCH_METHOD = "bm25"

.\.venv\Scripts\python.exe scripts/check-local.py
if ($LASTEXITCODE -ne 0) { throw "Preflight local lỗi." }
.\.venv\Scripts\python.exe scripts/check-live.py --backend-url http://127.0.0.1:8771 --ollama-url http://127.0.0.1:11434
if ($LASTEXITCODE -ne 0) { throw "Backend live/Ollama chưa sẵn sàng; kiểm tra Terminal A." }
.\.venv\Scripts\python.exe -m uvicorn footage_search.app:app --host 127.0.0.1 --port 8765
```

macOS/Linux:

```sh
unset LIVE_BACKEND_TOKEN FOOTAGE_DEMO_ID FOOTAGE_DEMO_TOKEN
export LIVE_ROLE=local
export FOOTAGE_ROOT="$PWD/data/local"
export LIVE_ROOT="$PWD/data/live-local"
export LIVE_BACKEND_URL=http://127.0.0.1:8771
export FOOTAGE_OLLAMA_URL=http://127.0.0.1:11434
export FOOTAGE_MODEL=qwen3-vl:2b-instruct
export FOOTAGE_TEXT_MODEL=qwen3-vl:2b-instruct
export FOOTAGE_SEARCH_METHOD=bm25

.venv/bin/python scripts/check-local.py && \
  .venv/bin/python scripts/check-live.py --backend-url http://127.0.0.1:8771 --ollama-url http://127.0.0.1:11434 && \
  .venv/bin/python -m uvicorn footage_search.app:app --host 127.0.0.1 --port 8765
```

Mở [Kho video](http://127.0.0.1:8765/#kho-video) bằng Chrome → **Thu trực tiếp** → điền khu vực/mã camera → **Kết nối camera**, cho phép camera. Trong Tra cứu có thể chọn upload, live hoặc cả hai; chỉ tìm đến snapshot đã xử lý, không tự cập nhật kết quả cũ. Đổi tab không dừng thu. Bấm **Dừng thu** để hoàn tất; phiên ở lại kho và tra cứu được sau khi mở lại cả hai terminal với **đúng đường dẫn dữ liệu cũ**. Phát bằng chứng dùng bbox đã ghi cho track; khoảng không có detection sẽ không vẽ box. Phiên cũ không có metadata tracking dày có thể chỉ xem được video hoặc các mốc bbox thưa.

Tất cả video live/caption/index lúc này ở ổ đĩa partner, không được đẩy lên VPS của chủ dự án. Giữ video đến khi người dùng chủ động xóa; không xóa thư mục `data/live-local` để kết thúc demo. Live và upload cùng chia sẻ Qwen local; cảnh đông có thể chậm dù UI vẫn đang thu và bỏ bớt mẫu phân tích.

## 6. Kết thúc buổi chạy

1. Nếu đang thu, bấm **Dừng thu** và đợi phần đã nhận hoàn tất. Với upload, đợi clip đang xử lý báo **Sẵn sàng** hoặc lỗi đã được hiển thị.
2. `Ctrl+C` terminal app 8765, rồi terminal backend 8771 nếu có.
3. Nếu tự mở `ollama serve`, `Ctrl+C` terminal đó khi không dùng nữa. Nếu dùng Ollama app/service, có thể giữ cho lần sau hoặc thoát app/dừng service do mình quản lý.

Không dùng `scripts/demo.sh stop` cho các tiến trình local này; đó là controller của cấu hình VPS riêng. Video/index đã lưu vẫn còn khi mở lại đúng roots.

## 7. GPU và xử lý lỗi

- `FOOTAGE_DEVICE` chỉ chọn thiết bị cho **YOLO**, không chọn thiết bị cho Qwen/Ollama. Nếu muốn buộc detector CPU, đặt `$env:FOOTAGE_DEVICE="cpu"` trên PowerShell hoặc `export FOOTAGE_DEVICE=cpu` trên macOS/Linux trước preflight/app. Nếu từng ép CUDA trên máy khác, xóa biến này để dùng mặc định của máy mới.
- Muốn dùng NVIDIA cho detector, cài PyTorch CUDA đúng OS/driver theo [bộ chọn PyTorch](https://pytorch.org/get-started/locally/) vào **cùng `.venv`** bằng `uv pip install --python <python-của-venv> ...`. Kiểm tra CUDA trước khi đặt thiết bị 0. Ollama có cơ chế dùng GPU riêng; một bên nhận GPU không chứng minh bên kia cũng đã nhận.
- Windows lỗi DLL: xem [VC++ Redistributable x64](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist). Linux lỗi thư viện hệ thống OpenCV: cài đúng thư viện distro báo thiếu, không đổi source sang MPS/CUDA để né lỗi import.
- Preflight thiếu FFmpeg: xem [xử lý lỗi setup](setup.md#xử-lý-lỗi), dùng `IMAGEIO_FFMPEG_EXE` trỏ tới FFmpeg tương thích đã cài. Không cần tải model lại để sửa FFmpeg.
- Ollama không kết nối: kiểm tra 11434, app/service Ollama và `FOOTAGE_OLLAMA_URL`; partner local không dùng 11435/18771 của SSH tunnel. Chỉ chạy một Ollama ở cổng đã chọn.
- Live báo unavailable: kiểm tra Terminal A và cổng 8771; thử `check-live.py` với cả hai URL local như trên. Upload vẫn dùng được khi chọn riêng nguồn upload và Ollama còn khỏe. Nếu live mới hoạt động sau khi cập nhật mã, khởi động lại app và backend của mình để cả hai nhận cùng revision.
- Truy vấn trang phục live có thể cần xác minh ảnh bằng model, nên lượt đầu chậm hơn và các mốc thiếu bằng chứng có thể giữ **chưa xác minh**. Không xem mốc đã xử lý là cam kết đã nhận diện đầy đủ mọi người.
- Cổng bận: dừng đúng process mình đã mở ở terminal cũ rồi chạy lại. Chỉ chạy một app cho mỗi kho upload và một backend cho mỗi live root.
- Thiếu RAM/VRAM hoặc tốc độ thấp: giảm độ dài clip/cảnh cần demo; giữ BM25 và xem skipped/lag của live. Chưa có số đo native trên máy partner để bảo đảm tốc độ.

## 8. Phạm vi kiểm chứng

[Rà soát source và bằng chứng fixture](partner-local-verification-20261210.md) ghi rõ những gì đã kiểm tra và giới hạn. Không tải model, không tạo môi trường mới, không mở Ollama/YOLO/webcam thật hoặc giả lập máy partner để cài lại từ đầu trên Mac chủ dự án. Các lệnh cài/tải ở trên là hướng dẫn để partner tự chạy trên máy của mình khi thiếu dependency.
