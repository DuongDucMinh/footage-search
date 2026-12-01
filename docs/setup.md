# Cài đặt và vận hành footage-search

[Cài đặt nhanh trong README](../README.md#bắt-đầu) dùng Python 3.11, `uv`, YOLO11n và Qwen3-VL 2B qua Ollama. FastAPI phục vụ cả API lẫn giao diện trong cùng tiến trình Uvicorn. SQLite được tạo lúc chạy lần đầu. `imageio-ffmpeg` cung cấp FFmpeg khi wheel có binary cho nền tảng.

## Chuẩn bị theo máy

| Thành phần | macOS | Windows |
| --- | --- | --- |
| Terminal | Terminal với zsh hoặc bash. | PowerShell. Dùng `curl.exe` để gọi chương trình curl. |
| Python | `uv venv --python 3.11` tạo `.venv/bin/python`. | `uv venv --python 3.11` tạo `.venv\Scripts\python.exe`. |
| Ollama | Cài và mở từ Applications. Mở app một lần để cài CLI nếu được hỏi. | Cài Ollama bản Windows và mở từ Start. Mở terminal mới khi cần cập nhật PATH. |
| Detector | Ưu tiên MPS khi khả dụng, rồi dùng CPU. | CPU theo mặc định. NVIDIA CUDA cần PyTorch và driver tương thích. |

Lộ trình nhanh dành cho Apple Silicon và Windows 64-bit. Mac Intel chạy CPU và cần các bản Python, PyTorch và Ollama có gói tương thích. Qwen3-VL 2B Instruct cần Ollama từ **0.12.7** và tải khoảng **1,9 GB**. Dành thêm dung lượng cho môi trường Python, video nguồn, bản chuyển mã và ảnh crop. [Ollama macOS](https://docs.ollama.com/macos) · [Ollama Windows](https://docs.ollama.com/windows) · [Model Qwen](https://ollama.com/library/qwen3-vl:2b-instruct)

Dùng `uv --version` và `ollama --version` để kiểm tra cài đặt. Nếu dùng Ollama CLI độc lập, chạy `ollama serve` trong terminal riêng và dùng terminal thứ hai cho dự án. Khi `/api/tags` đã trả kết quả thì có thể dùng dịch vụ hiện đang chạy.

| Kiểm tra | macOS | Windows PowerShell |
| --- | --- | --- |
| Ollama lắng nghe | `curl -f http://127.0.0.1:11434/api/tags` | `Invoke-RestMethod http://127.0.0.1:11434/api/tags` |
| Python, FFmpeg, SQLite FTS5, weights và tag model | `.venv/bin/python scripts/check-local.py` | `.\.venv\Scripts\python.exe scripts\check-local.py` |
| API chạy | `curl -f http://127.0.0.1:8765/api/clips` | `Invoke-RestMethod http://127.0.0.1:8765/api/clips` |

## Nạp và tra cứu một video

Bắt đầu với một clip khoảng 10–30 giây có người đủ gần để thấy trang phục. Có thể dùng video bạn được phép phân tích hoặc tải clip MOT17 sau. [Nguồn MOT17 và điều khoản CC BY-NC-SA 3.0](https://motchallenge.net/data/MOT17/)

```sh
# macOS
mkdir -p data/demo
curl -fL -o data/demo/MOT17-09.mp4 https://motchallenge.net/sequenceVideos/MOT17-09-DPM-raw.mp4
```

```powershell
# Windows
New-Item -ItemType Directory -Force data\demo | Out-Null
curl.exe -fL -o data\demo\MOT17-09.mp4 https://motchallenge.net/sequenceVideos/MOT17-09-DPM-raw.mp4
```

1. Mở [localhost:8765](http://127.0.0.1:8765), chọn **Kho video → Nạp clip**. Đặt khu vực `demo`, camera `MOT17-09` và chọn MP4. Giờ bắt đầu ghi là tùy chọn. Khi có giờ ghi, nhập ISO 8601 kèm múi giờ hoặc độ lệch UTC.
2. Đợi trạng thái **Sẵn sàng**. Thời gian nạp phụ thuộc số người và số quan sát phải sinh caption. [Số đo trên MOT17](benchmark-followup-004.md).
3. Sang **Tra cứu**, chọn khu vực `demo` và thử `người mặc áo xanh dương và đội mũ lưỡi trai trắng`. Bấm thẻ để mở mốc và đọc kết luận từng điều kiện. Báo cáo MOT17 có mốc tham chiếu ở khoảng **4 giây** trên clip này.
4. Khi cần kết quả cố định để kiểm tra UI và player, dùng [kho giả lập](../README.md#xem-giao-diện-với-dữ-liệu-giả-lập).

![Kho video và biểu mẫu nạp clip, dùng kho giả lập](images/library-fixture.png)

## Cấu hình môi trường

Đặt biến ở terminal khởi động Uvicorn. Hai ví dụ sau buộc detector dùng CPU và tạo kho riêng.

```sh
export FOOTAGE_DEVICE=cpu
export FOOTAGE_ROOT="$PWD/data/local-cpu-demo"
.venv/bin/python -m uvicorn footage_search.app:app --host 127.0.0.1 --port 8765
```

```powershell
$env:FOOTAGE_DEVICE = "cpu"
$env:FOOTAGE_ROOT = Join-Path (Get-Location) "data\local-cpu-demo"
.\.venv\Scripts\python.exe -m uvicorn footage_search.app:app --host 127.0.0.1 --port 8765
```

| Biến | Mặc định | Khi cần đổi |
| --- | --- | --- |
| `FOOTAGE_ROOT` | `data/local` | Dùng kho riêng cho một lượt thử. Chạy lệnh từ gốc repo. |
| `FOOTAGE_OLLAMA_URL` | `http://127.0.0.1:11434` | Ollama dùng cổng khác hoặc qua tunnel. Đặt URL gốc, ví dụ `http://127.0.0.1:11435`. |
| `FOOTAGE_MODEL` | `qwen3-vl:2b-instruct` | Đổi model sinh caption. Pull tag trên máy chạy Ollama. |
| `FOOTAGE_TEXT_MODEL` | Cùng tag với model ảnh | Đổi model tách và chấm truy vấn. |
| `FOOTAGE_DETECTOR` | `models/yolo11n.pt` | Weights detector ở vị trí khác. |
| `FOOTAGE_DEVICE` | MPS nếu khả dụng trên macOS, CPU trong các trường hợp còn lại | Chọn `cpu` để kiểm tra tương thích hoặc `0` cho GPU NVIDIA đầu tiên sau khi PyTorch nhận CUDA. |
| `FOOTAGE_CAPTION_INTERVAL` | `4` giây | Khoảng tối thiểu giữa hai caption cùng track. Tăng giá trị sẽ lấy mẫu thưa hơn. |
| `FOOTAGE_CAPTION_STYLE` | `free` | Các biến thể `free_visible`, `free_grounded`, `free_target`, `lines`, `json` dành cho thử nghiệm. |
| `FOOTAGE_SEARCH_METHOD` | `exhaustive` | `bm25`, `dense` hoặc `hybrid` chọn đường tìm mặc định và chuẩn bị index tương ứng lúc nạp. |
| `FOOTAGE_EMBEDDING_MODEL`, `FOOTAGE_EMBEDDING_REVISION` | `intfloat/multilingual-e5-small`, revision tự phân giải | Ghim model/revision để tái lập benchmark dense hoặc hybrid. |

Trong UI, mở **Thử phương pháp tra cứu** để chọn BM25, dense hoặc hybrid theo truy vấn. BM25 vẫn dùng Qwen tách câu và xác minh các trường hợp cần thêm ngữ cảnh. Dense và hybrid cần extra `retrieval` và tải E5 khi cache trống.

```sh
# macOS
uv pip install --python .venv/bin/python -e ".[vision,test,retrieval]"
```

```powershell
# Windows
uv pip install --python .venv\Scripts\python.exe -e ".[vision,test,retrieval]"
```

Để dùng **NVIDIA trên Windows**, cài PyTorch CUDA theo [bộ chọn chính thức](https://pytorch.org/get-started/locally/) vào cùng `.venv`. Kiểm tra `.\.venv\Scripts\python.exe -c "import torch; print(torch.cuda.is_available())"` và đặt `$env:FOOTAGE_DEVICE = "0"` khi kết quả là `True`. Thiết lập này chỉ dành cho detector.

## Xử lý lỗi

| Triệu chứng | Kiểm tra và xử lý |
| --- | --- |
| Thiếu `uv` hoặc `ollama` | Cài từ trang chính thức và mở terminal mới. |
| Ollama không phản hồi hoặc thiếu tag | Kiểm tra `/api/tags`, pull đúng model trên máy thực sự chạy Ollama, rồi chạy lại preflight. |
| `DLL load failed` trên Windows | Xác nhận Python 64-bit, cài [Microsoft Visual C++ Redistributable x64](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) rồi chạy lại preflight. |
| Thiếu weights hoặc FFmpeg | Chạy từ gốc repo, kiểm tra `models/yolo11n.pt`. Khi wheel thiếu binary tương thích, cài FFmpeg rồi đặt `IMAGEIO_FFMPEG_EXE` thành đường dẫn tuyệt đối tới chương trình. |
| CUDA/MPS không khả dụng hoặc thiếu bộ nhớ | Thử `FOOTAGE_DEVICE=cpu` cho detector và mở lại Uvicorn. Nếu lỗi xuất phát từ Qwen, xem log của Ollama. |
| Cổng `8765` đã được dùng | Đổi `--port 8767` rồi mở `http://127.0.0.1:8767`. |
| Clip chờ lâu hoặc lỗi | Xem log Uvicorn, `data/local/traces.jsonl` và trạng thái trong **Kho video**. Chạy một tiến trình app cho mỗi kho. Sau khi sửa nguyên nhân, bấm **Thử lại**. |
| Clip cũ thiếu khung theo người | Chọn **Tạo khung theo dõi** trong **Kho video**. |
| Tra cứu không có thẻ hoặc chỉ khớp một phần | Kiểm tra khu vực, camera, giờ ghi và trạng thái từng điều kiện. Thuộc tính bị che hoặc thiếu trong caption được ghi **chưa xác minh**. |
| Dense/hybrid lỗi tải E5 | Kiểm tra extra `retrieval`, kết nối tới Hugging Face và cache hoặc revision đã ghim. |

Giữ server ở `127.0.0.1` khi phát triển local. Kho chứa video nguồn, bản phát, ảnh bằng chứng và trace, nên đặt trên ổ cục bộ. [Kiến trúc lưu trữ](architecture.md#hợp-đồng-cho-mvp-local) · [Workflow bàn giao](workflow.md)
