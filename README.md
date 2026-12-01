# footage-search

Tra cứu người trong video đã ghi bằng mô tả ngoại hình tiếng Việt. Nạp clip theo khu vực và camera, đợi lập chỉ mục, rồi mở video từ thẻ kết quả. Mỗi thẻ cho biết điều kiện nào **khớp**, **không khớp** hoặc **chưa xác minh** tại mốc bằng chứng.

![Bốn thẻ kết quả trên dữ liệu giả lập](docs/images/search-fixture.png)

## Bắt đầu

1. Cài [Git](https://git-scm.com/downloads), [uv](https://docs.astral.sh/uv/getting-started/installation/) và [Ollama](https://ollama.com/download). Mở Ollama. `uv` sẽ chuẩn bị Python 3.11 khi tạo môi trường.
2. Chạy các lệnh theo hệ điều hành. Dùng Terminal trên macOS và PowerShell trên Windows.
3. Mở [localhost:8765](http://127.0.0.1:8765). Trong **Kho video**, nạp một clip ngắn có người nhìn rõ. Khi clip **Sẵn sàng**, sang **Tra cứu**, chọn khu vực và nhập mô tả theo clip.

### macOS · Terminal

```sh
git clone https://github.com/DuongDucMinh/footage-search.git
cd footage-search
uv venv --python 3.11
uv pip install --python .venv/bin/python -e ".[vision,test]"
mkdir -p models
curl -fL -o models/yolo11n.pt https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt
ollama pull qwen3-vl:2b-instruct
.venv/bin/python scripts/check-local.py
.venv/bin/python -m uvicorn footage_search.app:app --host 127.0.0.1 --port 8765
```

### Windows · PowerShell

```powershell
git clone https://github.com/DuongDucMinh/footage-search.git
Set-Location footage-search
uv venv --python 3.11
uv pip install --python .venv\Scripts\python.exe -e ".[vision,test]"
New-Item -ItemType Directory -Force models | Out-Null
curl.exe -fL -o models\yolo11n.pt https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt
ollama pull qwen3-vl:2b-instruct
.\.venv\Scripts\python.exe scripts\check-local.py
.\.venv\Scripts\python.exe -m uvicorn footage_search.app:app --host 127.0.0.1 --port 8765
```

Trên Apple Silicon, detector ưu tiên MPS khi PyTorch nhận thiết bị. Windows mặc định dùng CPU cho detector. Ollama quản lý thiết bị cho Qwen riêng. Xem [hướng dẫn cài đặt, video mẫu, CUDA và cách xử lý lỗi](docs/setup.md).

## Xem giao diện với dữ liệu giả lập

Sau khi cài extra `test`, khởi động một kho mẫu tạm để kiểm tra giao diện, xếp thẻ và mở video. Có thể chạy trên máy chưa tải model.

```sh
# macOS
.venv/bin/python -m uvicorn --app-dir tests fixture_server:app --host 127.0.0.1 --port 8766
```

```powershell
# Windows
.\.venv\Scripts\python.exe -m uvicorn --app-dir tests fixture_server:app --host 127.0.0.1 --port 8766
```

Mở [localhost:8766](http://127.0.0.1:8766), chọn **school** và tìm `áo sọc, mũ trắng, túi giấy`. Thẻ đầu là **G639 · first.mp4**, điểm **100%**, mở tại **1,100 giây**. Các ảnh giao diện trong tài liệu lấy từ kho mẫu này.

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
| So Qwen, BM25, dense và hybrid | [Benchmark 003](docs/benchmark-hybrid.md) · [Follow-up 004 trên MOT17](docs/benchmark-followup-004.md) |
| Thiết lập coding agent | [AGENTS.md](AGENTS.md) · [Hướng dẫn client](docs/agent-setup.md) · [Bản gốc .claude](.claude/README.md) |

Chạy test bằng `.venv/bin/python -m pytest -q` trên macOS hoặc `.\.venv\Scripts\python.exe -m pytest -q` trên Windows. Video, kho SQLite, weights và log thử nghiệm nằm trong các thư mục đã được Git ignore.
