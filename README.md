# footage-search

Tra cứu người theo mô tả ngoại hình tiếng Việt trong video đã nạp và các phiên camera trực tiếp. Ví dụ, tìm người mặc áo trắng trong một phần khung hình, rồi mở video ngay tại mốc có bằng chứng.

![Trang mở đầu với camera minh họa, nút Bắt đầu tra cứu và Thử với áo trắng](docs/images/readme-home.webp)

## Bắt đầu

| Cách chạy | Hướng dẫn |
| --- | --- |
| Nạp và tra cứu video trên Windows, macOS hoặc Linux | Làm theo các bước bên dưới. App và kho video chạy trên máy của bạn. |
| Thêm camera trên máy của thành viên nhóm | Chạy thêm backend live trên cùng máy, cổng 8771. [Thiết lập hoàn toàn local](docs/partner-local-setup.md#5-tùy-chọn-camera-trực-tiếp-cũng-chạy-hoàn-toàn-local) |
| Demo trên Mac của chủ dự án với Google Cloud VPS | Dùng `./scripts/demo.sh status`, `start` và `stop` theo hướng dẫn launcher. App và kho upload ở Mac, Ollama và backend live ở VPS qua SSH tunnel. [Hướng dẫn Mac/VPS](docs/live-startup.md) |

### 1. Lấy mã nguồn và chọn video

Mở thư mục chứa `pyproject.toml` trong bản ZIP của nhóm, hoặc clone dự án.

```sh
git clone https://github.com/DuongDucMinh/footage-search.git
cd footage-search
```

- **Thử nhanh với một clip ngắn.** Dùng video bạn có quyền xử lý, hoặc lấy `MOT17-07-street-00-10.mp4` từ bộ 7 clip MEVA/MOT17. Gói bàn giao đặt các clip trong `data/demo-inputs/`. Trong bản clone, bộ này nằm ở `archive/demo-legacy/video-mau.zip`. [Giải nén và điền thông tin camera](docs/setup.md#nạp-bộ-7-video-demo-cho-nhóm)
- **Thử bộ PersonPath22.** Cài [Git LFS](https://git-lfs.com/), chạy `git lfs pull` và giải nén [video-demo-moi.zip](demo-videos/video-demo-moi.zip). ZIP gồm 10 video gốc, tài liệu nguồn và checksum. Chọn từng tệp để nạp trong **Kho video**.
- **Chạy kịch bản khoanh vùng M004.** Dùng clip `MOT17-04.mp4` đã xử lý tại camera `M004`. [Kịch bản 90 giây và mốc đối chiếu](docs/demo-region.md)

### 2. Cài và mở app local

Cài [uv](https://docs.astral.sh/uv/getting-started/installation/) và [Ollama](https://ollama.com/download), rồi mở Ollama hoặc khởi động service Ollama trên máy. Chạy khối lệnh phù hợp trong thư mục dự án. Với môi trường đã cài, chạy lại hai lệnh cuối để kiểm tra và mở app. Nếu `check-local.py` báo `ERROR`, xử lý trước khi chạy Uvicorn. [Cấu hình và xử lý lỗi](docs/setup.md#xử-lý-lỗi)

**macOS/Linux · Terminal**

```sh
uv venv --python 3.11
uv pip install --python .venv/bin/python -e ".[vision,test]"
mkdir -p models
curl -fL -o models/yolo11n.pt https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt
ollama pull qwen3-vl:2b-instruct
.venv/bin/python scripts/check-local.py
.venv/bin/python -m uvicorn footage_search.app:app --host 127.0.0.1 --port 8765
```

**Windows · PowerShell**

```powershell
uv venv --python 3.11
uv pip install --python .venv\Scripts\python.exe -e ".[vision,test]"
New-Item -ItemType Directory -Force models | Out-Null
curl.exe -fL -o models\yolo11n.pt https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt
ollama pull qwen3-vl:2b-instruct
.\.venv\Scripts\python.exe scripts/check-local.py
.\.venv\Scripts\python.exe -m uvicorn footage_search.app:app --host 127.0.0.1 --port 8765
```

### 3. Nạp video và gửi yêu cầu

1. Mở [trang đầu](http://127.0.0.1:8765/) và vào **Kho video → Nạp video có sẵn**. Chọn tệp, điền **Khu vực** và **Mã camera**, rồi bấm **Nạp và xử lý**. Nếu biết giờ bắt đầu ghi, nhập theo ISO 8601 kèm độ lệch UTC để lọc theo giờ ghi.
2. Khi clip báo **Sẵn sàng**, bấm **Tra cứu** trên dòng clip để chọn đúng nguồn. Để tìm qua nhiều nguồn, vào [Tra cứu](http://127.0.0.1:8765/#tra-cuu), chọn **Video đã nạp**, **Video thu trực tiếp** hoặc cả hai, rồi dùng **Bộ lọc thủ công** để giới hạn theo khu vực, camera, video hoặc phiên và giờ ghi.
3. Nhập mô tả rồi bấm **Gửi yêu cầu**. Với clip ngắn `MOT17-07-street-00-10.mp4`, thử `Tìm người mặc áo trắng và váy xanh lá`. Nút **Thử với áo trắng** ở trang đầu điền câu mẫu để bạn tự gửi. Nếu kho có đúng một clip `MOT17-04.mp4` của M004 đã có dữ liệu theo dõi, nút này cũng chọn sẵn clip đó.

Giữ terminal chạy khi dùng app. Với app local khởi động bằng Uvicorn, dùng `Ctrl+C` khi đã xử lý xong và kết thúc buổi thử.

## Khoanh vùng và xem bằng chứng

- **Khoanh vùng trên video** dùng cho một clip đã nạp từ camera cố định. Chọn clip và kéo hình chữ nhật trên ảnh xem trước, hoặc dùng phím mũi tên rồi nhấn Enter ở mỗi góc. Tại mỗi mốc, ứng dụng xét điểm giữa cạnh dưới của khung người. Nếu vùng không có kết quả, bấm **Tìm lại toàn cảnh** để gửi lại cùng câu và nguồn.
- Trong **Kết quả tra cứu**, xem **Điều kiện AI đã hiểu**, **Phạm vi** và **Quá trình tìm kiếm** để đối chiếu câu hỏi với dữ liệu đã tìm. Tỷ lệ trên mỗi thẻ tính từ số điều kiện khớp tại cùng một mốc. Mỗi điều kiện có trạng thái **Khớp**, **Không khớp** hoặc **Chưa xác minh**.
- Mở một thẻ hoặc chọn mốc trong **Dòng thời gian theo video** để mở trình phát tại mốc bằng chứng. Khi có dữ liệu theo dõi, có thể bật **Khung người theo dõi** và **Zoom theo người**, rồi đối chiếu với **Ảnh bằng chứng**. Với tìm theo vùng, chấm vàng đánh dấu vị trí được xét tại mốc gốc.

![Kết quả tra cứu với điều kiện, phạm vi, dòng thời gian theo video và các thẻ xếp theo độ khớp](docs/images/readme-search.webp)

Ảnh kết quả dùng kho thử với video nền màu và các mốc giả lập. [Chạy lại ví dụ trên máy](docs/workflow.md#kiểm-tra-giao-diện-với-kho-thử)

## Thu và tra cứu camera trực tiếp

1. Bật backend live theo cấu hình của bạn. [Chạy trên cùng máy](docs/partner-local-setup.md#5-tùy-chọn-camera-trực-tiếp-cũng-chạy-hoàn-toàn-local) · [Chạy trên Mac và VPS](docs/live-startup.md)
2. Mở [Kho video](http://127.0.0.1:8765/#kho-video) trong Chrome, chọn **Thu trực tiếp**, điền khu vực và mã camera, rồi bấm **Kết nối camera** và cấp quyền truy cập camera.
3. Sang **Tra cứu** trong khi vẫn thu. Chọn **Video thu trực tiếp** hoặc bấm **Chọn phiên đang thu** để tìm riêng phiên hiện tại. Kết quả dựa trên phần đã xử lý tại thời điểm gửi yêu cầu. **Kho video** hiển thị riêng mốc video đã lưu và mốc có thể tra cứu.
4. Quay về **Kho video → Thu trực tiếp** và bấm **Dừng thu**. Sau khi hoàn tất, phiên vẫn ở trong kho để **Xem video** hoặc **Tra cứu**. Nếu backend live mất kết nối khi tìm cả hai nguồn, app trả phần video đã nạp kèm thông báo.

## Hệ thống xử lý thế nào

```mermaid
flowchart LR
    accTitle: Từ nguồn video đến mốc bằng chứng
    V["Video đã nạp"] --> W["FFmpeg chuẩn hóa video"]
    L["Camera trực tiếp"] --> T["Lưu video phiên theo đoạn"]
    W --> D["YOLO11n và ByteTrack trên khung hình lấy mẫu"]
    L --> D
    D --> C["Qwen3-VL mô tả ảnh người theo track"]
    C --> I[("SQLite · quan sát và chỉ mục")]
    I --> R["Lọc phạm vi, truy xuất và xác minh"]
    U["Mô tả tiếng Việt"] --> R
    R --> P["Thẻ, dòng thời gian và video tại mốc bằng chứng"]
    T --> P
```

Cấu hình mặc định dùng BM25 để truy xuất trên mô tả đã lập chỉ mục. Với video đã nạp, worker xét ảnh đầu tiên của mỗi track và lấy ảnh tiếp theo với khoảng cách tối thiểu mặc định 6 giây. Live lấy mẫu theo ngân sách và công bố dần bằng chứng trong lúc thu. [Kiến trúc và cách lưu bằng chứng](docs/architecture.md) · [Kiểm tra video đã nạp và phiên camera](docs/live-audit-20261223.md)

## Kiểm thử và tài liệu

- **Thử giao diện khi chưa có model.** Dùng kho giả lập ở cổng 8766 để kiểm tra bộ lọc, thẻ, dòng thời gian và trình phát. [Lệnh chạy và câu mẫu](docs/workflow.md#kiểm-tra-giao-diện-với-kho-thử)
- **Chạy kiểm thử tự động.** Dùng `.venv/bin/python -m pytest -q` trên macOS/Linux hoặc `.\.venv\Scripts\python.exe -m pytest -q` trên Windows. Dùng `node --test tests/*.mjs` để kiểm tra JavaScript nếu đã cài Node.js. [Workflow và lệnh kiểm chứng](docs/workflow.md)
- **Tìm hiểu yêu cầu và kết quả thử nghiệm.** [Phạm vi dự án](docs/project.md) · [Specs](docs/specs/) · [Quyết định phương pháp tra cứu](docs/search-method-decision.md) · [Benchmark](docs/benchmark-hybrid.md)
- **Làm việc với mã nguồn.** [Hướng dẫn dự án](AGENTS.md) · [Thiết lập coding agent](docs/agent-setup.md)
