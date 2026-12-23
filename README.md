# footage-search

Tra cứu người trong video đã ghi hoặc phiên camera trực tiếp bằng mô tả ngoại hình tiếng Việt. Nạp clip hoặc thu camera trong **Kho video**, rồi mở ảnh và video từ thẻ kết quả. Mỗi thẻ cho biết điều kiện nào **khớp**, **không khớp** hoặc **chưa xác minh** tại mốc bằng chứng.

![Giao diện thực tế trả kết quả tìm áo đen từ camera M012 và M017 trên hai clip MOT17](docs/images/search-real.jpg)

Ảnh chụp app cổng 8765 khi chạy câu **“Tìm người mặc áo đen ở đường phố và siêu thị”**. App đã tra cứu **2 clip từ 2 camera**. [Nguồn video và cách nạp](docs/setup.md#nạp-bộ-7-video-demo-cho-nhóm)

## Bắt đầu

**Partner chạy trên máy riêng (Windows, macOS hoặc Linux):** dùng [hướng dẫn hoàn toàn local](docs/partner-local-setup.md), gồm upload và camera trực tiếp với backend localhost. Không cần VPS/gcloud. Launcher `demo.sh` bên dưới chỉ dành cho cấu hình Mac/VPS của chủ dự án.

### 1. Chuẩn bị mã nguồn và video

Chọn cách lấy dự án theo tài liệu bạn nhận được.

- **Có gói demo của nhóm.** Giải nén ZIP và mở Terminal hoặc PowerShell trong thư mục `footage-search` chứa tệp `pyproject.toml`. Bộ 7 video nằm trong `data/demo-inputs/`.
- **Dùng Git.** Chạy hai lệnh dưới đây. Checkout mới có kho trống và gói video cũ `archive/demo-legacy/video-mau.zip`. Xem [hướng dẫn](docs/setup.md#nạp-bộ-7-video-demo-cho-nhóm). Bộ 10 video mới nằm trong `demo-videos/video-demo-moi.zip` và dùng Git LFS; cài Git LFS và chạy `git lfs pull` sau khi clone. ZIP có thông tin nguồn và checksum.

```sh
git clone https://github.com/DuongDucMinh/footage-search.git
cd footage-search
```

### 2. Cài môi trường và kiểm tra

Cài [uv](https://docs.astral.sh/uv/getting-started/installation/) và [Ollama](https://ollama.com/download), sau đó mở Ollama. Cài [Git](https://git-scm.com/downloads) nếu dùng lộ trình clone. Chạy từ thư mục chứa `pyproject.toml`. Lần đầu, `uv` có thể tải Python 3.11 và Ollama tải Qwen3-VL khoảng 1,9 GB.

**macOS/Linux · Terminal**

```sh
uv venv --python 3.11
uv pip install --python .venv/bin/python -e ".[vision,test]"
mkdir -p models
curl -fL -o models/yolo11n.pt https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt
ollama pull qwen3-vl:2b-instruct
.venv/bin/python scripts/check-local.py
```

**Windows · PowerShell**

```powershell
uv venv --python 3.11
uv pip install --python .venv\Scripts\python.exe -e ".[vision,test]"
New-Item -ItemType Directory -Force models | Out-Null
curl.exe -fL -o models\yolo11n.pt https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt
ollama pull qwen3-vl:2b-instruct
.\.venv\Scripts\python.exe scripts/check-local.py
```

Khi `check-local.py` báo `OK` cho model, detector, FFmpeg và SQLite, tiếp tục sang bước 3. Nếu có dòng `ERROR`, xem [xử lý lỗi](docs/setup.md#xử-lý-lỗi) rồi chạy lại lệnh kiểm tra. Bạn có thể dùng hai khối trên với môi trường ảo trực tiếp, không cần kích hoạt `.venv`.

### 3. Mở app, nạp video và tra cứu

Giữ Ollama chạy và khởi động app trong terminal của dự án.

| Hệ điều hành | Lệnh khởi động |
| --- | --- |
| macOS/Linux | `.venv/bin/python -m uvicorn footage_search.app:app --host 127.0.0.1 --port 8765` |
| Windows | `.\.venv\Scripts\python.exe -m uvicorn footage_search.app:app --host 127.0.0.1 --port 8765` |

[Trang mở đầu](http://127.0.0.1:8765/) có camera minh họa nhìn theo con trỏ. **Bắt đầu tra cứu** mở màn tìm kiếm. **Thử với áo trắng** điền câu mẫu để sửa hoặc gửi. Nếu kho có đúng một clip `MOT17-04.mp4` của M004 đã có dữ liệu bám vết, ứng dụng chọn sẵn clip đó. Bạn cũng có thể [vào thẳng Tra cứu](http://127.0.0.1:8765/#tra-cuu).

1. Mở [Kho video](http://127.0.0.1:8765/#kho-video), chọn **Nạp video có sẵn** và điền thông tin theo [bảng 7 video demo](docs/setup.md#nạp-bộ-7-video-demo-cho-nhóm). Với gói của nhóm, bắt đầu bằng `MOT17-07-street-00-10.mp4`. Nếu chưa có gói, dùng [clip công khai tải trực tiếp và câu hỏi đi kèm](docs/setup.md#nạp-và-tra-cứu-một-video).
2. Khi clip báo **Sẵn sàng**, bấm **Tra cứu** trên dòng clip để mở bộ lọc đúng nguồn. Với clip trên, gửi `Tìm người mặc áo trắng và váy xanh lá`.
3. Mở một thẻ và kiểm tra ảnh bằng chứng, trạng thái từng điều kiện và mốc video. Giữ terminal chạy trong suốt buổi thử. Dùng `Ctrl+C` để dừng app khi xong.

**Tìm trong một phần khung hình.** Mở **Khoanh vùng trên video**, chọn ảnh của một video đã nạp từ camera cố định và kéo hình chữ nhật trên ảnh. Có thể dùng các phím mũi tên và Enter để đặt hai góc. Gửi yêu cầu, mở thẻ hoặc chọn mốc trên dòng thời gian. Chấm vàng đánh dấu điểm giữa cạnh dưới khung người tại mốc bằng chứng. Nút **Bỏ vùng** giữ nguồn đã chọn. Khi kết quả rỗng, **Tìm lại toàn cảnh** bỏ vùng và gửi lại ngay. Xem [cách kiểm thử và số liệu M004](docs/demo-region.md).

**Nếu muốn thử nhiều nguồn**, nạp clip đường phố và siêu thị. Xóa bộ lọc đã chọn trước đó, rồi gửi `Tìm người mặc áo đen ở đường phố và siêu thị`. Phạm vi hiển thị phải gồm **M017** và **M012**.

**Thu trực tiếp (demo):** trước tiên bật backend live theo [hướng dẫn local cho partner](docs/partner-local-setup.md#5-tùy-chọn-camera-trực-tiếp-cũng-chạy-hoàn-toàn-local) hoặc [hướng dẫn Mac/VPS của chủ dự án](docs/live-startup.md). Trong **Kho video**, chọn **Thu trực tiếp**, điền khu vực/mã camera và bấm **Kết nối camera**. Phiên kết thúc nằm lại trong kho để xem và tra cứu sau. Tab **Tra cứu** cho chọn **Video đã nạp**, **Video thu trực tiếp**, hoặc **cả hai**; có thể tìm trong lúc camera vẫn thu trên phần dữ liệu đã xử lý. Trong cấu hình partner, video và dữ liệu live nằm trên máy partner; cấu hình Mac/VPS lưu dữ liệu live trên VPS và giữ phần tạm có giới hạn trên Mac. Khi backend live không khả dụng, tìm cả hai nguồn trả phần upload cùng cảnh báo. [Spec](docs/specs/004-live-camera-demo.md) · [Pilot VPS](docs/live-real-test-20261210.md). Chưa xác minh hiệu năng trong lớp 60 người.

**Mac của chủ dự án · bật/tắt toàn bộ demo:** từ thư mục repository, dùng `./scripts/demo.sh start` để bật VPS/backend/tunnel/app và mở trình duyệt; `./scripts/demo.sh stop` để hoàn tất thu/xử lý rồi tắt toàn bộ. `./scripts/demo.sh status` xem trạng thái. [Hướng dẫn launcher và log](docs/live-startup.md).

## Kiểm tra giao diện không cần model

Đây là chế độ tùy chọn dành cho nhóm phát triển. Nó dùng video nền màu và kết quả chuẩn bị sẵn để thử thẻ, bộ lọc và trình phát ở cổng **8766**. Muốn nạp và xử lý video thật, dùng app ở **8765**. [Lệnh chạy chế độ kiểm thử](docs/workflow.md#kiểm-tra-giao-diện-với-kho-thử).

## Hệ thống xử lý thế nào

```mermaid
flowchart LR
    accTitle: Từ clip tới bằng chứng
    V["Nạp clip"] --> W["FFmpeg → YOLO11n → ByteTrack"]
    W --> C["Qwen3-VL mô tả crop"]
    C --> D[("SQLite · caption, facts và chỉ mục")]
    U["Truy vấn tiếng Việt"] --> R["Lọc, truy xuất và xác minh"]
    D --> R
    R --> P["Thẻ và player tại mốc bằng chứng"]
```

## Tài liệu cho nhóm

| Tôi cần | Xem |
| --- | --- |
| Chạy bằng video thật, cấu hình hoặc xử lý lỗi | [Cài đặt và vận hành local](docs/setup.md) |
| Hiểu pipeline, model, chunking, retrieval và bằng chứng | [Kiến trúc hiện tại](docs/architecture.md) |
| Nắm phạm vi và tiêu chí nghiệm thu | [Phạm vi dự án](docs/project.md) · [Specs](docs/specs/) |
| Chạy test, làm việc trên nhánh và bàn giao | [Workflow phát triển](docs/workflow.md) |
| Hiểu phương pháp đang dùng và các thử nghiệm | [Quyết định phương pháp](docs/search-method-decision.md) · [Benchmark 003](docs/benchmark-hybrid.md) · [Follow-up 004 trên MOT17](docs/benchmark-followup-004.md) |
| Thiết lập coding agent | [AGENTS.md](AGENTS.md) · [Hướng dẫn client](docs/agent-setup.md) · [Bản gốc .claude](.claude/README.md) |

Chạy test bằng `.venv/bin/python -m pytest -q` trên macOS hoặc `.\.venv\Scripts\python.exe -m pytest -q` trên Windows. Video, kho SQLite, weights và log thử nghiệm nằm trong các thư mục đã được Git ignore.
