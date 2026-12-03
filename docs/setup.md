# Cài đặt và vận hành footage-search

[Cài đặt nhanh trong README](../README.md#bắt-đầu) dùng Python 3.11, `uv`, YOLO11n và Qwen3-VL 2B qua Ollama. FastAPI phục vụ cả API lẫn giao diện trong cùng tiến trình Uvicorn. SQLite được tạo lúc chạy lần đầu. `imageio-ffmpeg` cung cấp FFmpeg khi wheel có binary cho nền tảng.

Dùng [README](../README.md#bắt-đầu) để cài từ đầu. Sau khi app chạy, chọn [bộ 7 video của nhóm](#nạp-bộ-7-video-demo-cho-nhóm) hoặc [một clip công khai tải trực tiếp](#nạp-và-tra-cứu-một-video).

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

## Nạp bộ 7 video demo cho nhóm

Bộ video nằm trong `demo-videos/video-mau.zip`. Sau khi clone repo, chạy lệnh tương ứng từ thư mục gốc dự án để giải nén 7 tệp vào cùng thư mục `demo-videos/`.

```sh
unzip -n demo-videos/video-mau.zip -d demo-videos
```

```powershell
Expand-Archive -LiteralPath .\demo-videos\video-mau.zip -DestinationPath .\demo-videos
```

Nếu đã có video giải nén từ trước, kiểm tra nội dung thư mục trước khi chạy lại. Với gói ZIP bàn giao đã nhận trước đây, video nằm trong `data/demo-inputs/`. Mỗi máy tạo kho SQLite và chỉ mục riêng khi nạp clip.

1. Chạy app theo [README](../README.md#bắt-đầu) và mở **[Kho video](http://127.0.0.1:8765/#kho-video)**.
2. Bấm **Nạp clip**. Chọn tệp và điền **Khu vực**, **Mã camera**, **Tên camera** theo bảng. Để trống **Giờ bắt đầu ghi** cho bộ này. Mốc bằng chứng tính từ đầu từng đoạn trích.
3. Bấm **Nạp và xử lý** cho từng tệp. Kiểm tra cả 7 dòng báo **Sẵn sàng**. Worker xử lý lần lượt, có thể tiếp tục nạp khi một clip khác đang chạy.
4. Thử câu `Tìm người mặc áo đen ở đường phố và siêu thị`. Phạm vi phải gồm **M017** và **M012**. Thử thêm `Tìm người mặc áo trắng và váy xanh lá tại camera M017`, rồi mở thẻ để xem mốc bằng chứng.

| Tệp trong `demo-videos/` | Khu vực | Mã camera | Tên camera |
| --- | --- | --- | --- |
| `G639-source-00m20s-to-00m42s.mp4` | `school` | `G639` | Lối đi cạnh tòa nhà |
| `G336-source-00m20s-to-00m42s.mp4` | `school` | `G336` | Đường vòng sân trường |
| `G421 - Sảnh trong nhà.mp4` | `school` | `G421` | Sảnh trong nhà |
| `G329 - Cầu thang trong nhà.mp4` | `admin` | `G329` | Cầu thang trong nhà |
| `G507 - Phòng chờ.mp4` | `bus` | `G507` | Phòng chờ |
| `MOT17-07-street-00-10.mp4` | `Đườg phố` | `M017` | đường phố |
| `MOT17-12-mall-04-14.mp4` | `Mall` | `M012` | Siêu thị |

`Đườg phố` giữ nguyên giá trị khu vực của kho hiện tại. Tên camera **đường phố** dùng chính tả đầy đủ để nhận diện trong câu truy vấn.

Gói tái lập cùng tệp đầu vào và luồng xử lý. Khi nạp lại, app tạo tracking, caption và chỉ mục trên máy của mỗi người. Cấu hình mặc định trong gói là BM25, Qwen3-VL 2B, prompt `free_target` và khoảng cách 6 giây giữa các caption cùng track. Kho đã dùng trước đây có một số clip lập chỉ mục ở 4 giây với caption tự do, nên thẻ, mốc và thời gian chạy có thể khác. Ưu tiên kiểm tra phạm vi camera và mở bằng chứng để đối chiếu.

### Kiểm tra trên giao diện

Kho video dưới đây đã xử lý xong cả 7 đoạn MEVA và MOT17. Nút **Nạp clip** nằm ở góc trên bên phải. Bấm tên một clip đã sẵn sàng để giới hạn truy vấn vào clip đó.

![Kho video thực tế có 7 clip ở trạng thái Sẵn sàng, với ảnh xem trước lấy từ từng video](images/library-real.jpg)

Sau khi gửi câu tìm áo đen ở đường phố và siêu thị, mở thẻ **M012 · 00:06** rồi chọn **Xem mốc 00:06 trong video**. Trình phát bên dưới đã tua tới mốc đó và hiển thị khung quanh người được chọn cùng chi tiết điều kiện khớp.

![Trình phát của clip MOT17-12 tại 00:06, có khung người và chi tiết khớp áo đen](images/evidence-real.jpg)

### Nguồn và giấy phép

Năm đoạn MEVA được cắt và mã hóa lại từ bộ dữ liệu của Kitware và IARPA, phát hành theo [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Hai đoạn MOT17 được cắt từ video gốc [MOT17-07](https://motchallenge.net/sequenceVideos/MOT17-07-DPM-raw.mp4) và [MOT17-12](https://motchallenge.net/sequenceVideos/MOT17-12-DPM-raw.mp4), lần lượt ở 00:00–00:10 và 00:04–00:14. MOTChallenge công bố bộ dữ liệu theo **CC BY-NC-SA 3.0** và ghi nhận điều khoản bổ sung có thể áp dụng với sequence bên thứ ba. Gói gồm bảng nguồn của 7 đoạn. [MEVA](https://mevadata.org/) · [MOT17 và giấy phép](https://motchallenge.net/data/MOT17/#license).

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
2. Theo dõi trạng thái trong Kho video. Phần trăm chạy theo các giai đoạn. Trong bước phân tích, app cập nhật theo số khung hình đã xử lý. Đợi **Sẵn sàng** để tra cứu. Thời gian nạp phụ thuộc số người và số quan sát phải sinh caption. [Số đo trên MOT17](benchmark-followup-004.md).
3. Sang **Tra cứu** và gửi `Tìm người mặc áo xanh dương và đội mũ lưỡi trai trắng ở camera MOT17-09`. Bạn cũng có thể chọn khu vực `demo` trong **Bộ lọc thủ công**. Bấm thẻ để xem ảnh và video tại mốc. Báo cáo MOT17 có mốc tham chiếu ở khoảng **4 giây** trên clip này.

Trong **Bộ lọc thủ công**, camera hiện tên ngắn bên cạnh mã. Tên hiển thị thuộc từng khu vực và mã camera. Các tên camera MEVA mẫu mô tả cảnh nhìn thấy trong clip. Khi nạp clip, có thể đặt **Tên camera** cho nguồn. Chọn giờ ghi bằng lịch và ô giờ, rồi chọn múi giờ thiết bị hoặc độ lệch UTC phù hợp. Bỏ trống giờ để bắt đầu từ đầu ngày hoặc kết thúc vào cuối ngày.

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
| `FOOTAGE_CAPTION_INTERVAL` | `6` giây | Khoảng tối thiểu giữa hai caption cùng track. Tăng giá trị sẽ lấy mẫu thưa hơn. |
| `FOOTAGE_CAPTION_STYLE` | `free_target` | `free` khôi phục prompt cũ. Các lựa chọn khác gồm `free_visible`, `free_grounded`, `lines` và `json`. |
| `FOOTAGE_SEARCH_METHOD` | `bm25` | Chọn `exhaustive` để đối chứng bằng Qwen chấm toàn bộ. `dense` và `hybrid` chuẩn bị index tương ứng lúc nạp. |
| `FOOTAGE_EMBEDDING_MODEL`, `FOOTAGE_EMBEDDING_REVISION` | `intfloat/multilingual-e5-small`, revision tự phân giải | Ghim model/revision để tái lập benchmark dense hoặc hybrid. |

App dùng cấu hình tra cứu của máy chủ. Nhóm phát triển có thể so BM25, dense và hybrid qua script benchmark. BM25 dùng Qwen để tách câu và xác minh các trường hợp cần thêm ngữ cảnh. Dense và hybrid cần extra `retrieval` và tải E5 khi cache trống. [Quyết định phương pháp](search-method-decision.md).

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
| Ollama không phản hồi hoặc thiếu tag | Mở Ollama, kiểm tra `/api/tags`, chạy `ollama pull qwen3-vl:2b-instruct` trên máy chạy Ollama rồi chạy lại `check-local.py`. Nếu dùng cổng khác, đặt `FOOTAGE_OLLAMA_URL` trong cùng terminal với lệnh kiểm tra và lệnh mở app. |
| `DLL load failed` trên Windows | Xác nhận Python 64-bit, cài [Microsoft Visual C++ Redistributable x64](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) rồi chạy lại preflight. |
| Thiếu weights hoặc FFmpeg | Chạy từ gốc repo, kiểm tra `models/yolo11n.pt`. Khi wheel thiếu binary tương thích, cài FFmpeg rồi đặt `IMAGEIO_FFMPEG_EXE` thành đường dẫn tuyệt đối tới chương trình. |
| CUDA/MPS không khả dụng hoặc thiếu bộ nhớ | Thử `FOOTAGE_DEVICE=cpu` cho detector và mở lại Uvicorn. Nếu lỗi xuất phát từ Qwen, xem log của Ollama. |
| Cổng `8765` đã được dùng | Mở cổng 8765 để kiểm tra app đã chạy chưa. Nếu cần chạy bản mới, dừng app ở terminal cũ bằng `Ctrl+C` rồi khởi động lại trên 8765. |
| Clip chờ lâu hoặc lỗi | Kiểm tra trạng thái trong **Kho video**, terminal Uvicorn và `traces.jsonl` trong thư mục kho. Kho mặc định là `data/local`. Chạy một tiến trình app cho mỗi kho. Sau khi sửa nguyên nhân, bấm **Thử lại**. |
| Clip cũ thiếu khung theo người | Chọn **Tạo khung theo dõi** trong **Kho video**. |
| Tra cứu không có thẻ hoặc chỉ khớp một phần | Kiểm tra khu vực, camera, giờ ghi và trạng thái từng điều kiện. Thuộc tính bị che hoặc thiếu trong caption được ghi **chưa xác minh**. |
| Dense/hybrid lỗi tải E5 | Kiểm tra extra `retrieval`, kết nối tới Hugging Face và cache hoặc revision đã ghim. |

Giữ server ở `127.0.0.1` khi phát triển local. Kho chứa video nguồn, bản phát, ảnh bằng chứng và trace, nên đặt trên ổ cục bộ. [Kiến trúc lưu trữ](architecture.md#hợp-đồng-cho-mvp-local) · [Workflow bàn giao](workflow.md)
