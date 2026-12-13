# Cài đặt và vận hành footage-search

[Cài đặt nhanh trong README](../README.md#bắt-đầu) dùng Python 3.11, `uv`, YOLO11n và Qwen3-VL 2B qua Ollama. FastAPI phục vụ cả API lẫn giao diện trong cùng tiến trình Uvicorn. SQLite được tạo lúc chạy lần đầu. `imageio-ffmpeg` cung cấp FFmpeg khi wheel có binary cho nền tảng.

Dùng [README](../README.md#bắt-đầu) để cài từ đầu. Sau khi app chạy, chọn [bộ 7 video của nhóm](#nạp-bộ-7-video-demo-cho-nhóm) hoặc [một clip công khai tải trực tiếp](#nạp-và-tra-cứu-một-video).

## Partner chạy hoàn toàn local

[Hướng dẫn riêng Windows PowerShell và macOS/Linux](partner-local-setup.md) có lệnh cài dependency/model trên máy partner, chạy hằng ngày, backend camera localhost và dừng. Qwen ở 11434, app 8765, backend live tùy chọn 8771; không cần gcloud/SSH. Phần VPS bên dưới chỉ áp dụng máy chủ dự án. [Rà soát tương thích source](partner-local-verification-20261210.md).

## Qwen trên VPS của chủ dự án

Đây là cấu hình máy phát triển của chủ dự án, không phải yêu cầu đối với các máy khác. Qwen/Ollama chạy trên VM `footage-ollama`, project `project-81161ad2-4ad2-43bd-8b1`, zone `asia-southeast1-c`. Ứng dụng, kho video, YOLO và embedding E5 chạy trên Mac. Ưu tiên dùng cấu hình này cho thử nghiệm cần Qwen; không yêu cầu cài lại model trên Mac. Kiểm tra tunnel và dịch vụ đã chạy trước khi tạo thêm kết nối. Không tự dừng app, tunnel hoặc VM do người dùng đang sử dụng; thời gian bật VM có thể phát sinh chi phí.

Khi cần mở VM và tunnel, từ Mac chạy:

```sh
gcloud compute instances start footage-ollama \
  --project=project-81161ad2-4ad2-43bd-8b1 --zone=asia-southeast1-c
gcloud compute ssh footage-ollama \
  --project=project-81161ad2-4ad2-43bd-8b1 --zone=asia-southeast1-c \
  --tunnel-through-iap -- -N -o ExitOnForwardFailure=yes \
  -L 127.0.0.1:11435:127.0.0.1:11434
```

Bỏ qua lệnh `start` nếu VM đã chạy. Giữ terminal tunnel mở. Trong terminal khác, từ gốc repo:

```sh
export FOOTAGE_OLLAMA_URL=http://127.0.0.1:11435
curl -f "$FOOTAGE_OLLAMA_URL/api/tags"
.venv/bin/python scripts/check-local.py
.venv/bin/python -m uvicorn footage_search.app:app --host 127.0.0.1 --port 8765
```

Khi chủ phiên đã dùng xong và không còn tác vụ cần VM, đợi clip xử lý xong, đóng app và tunnel do phiên đó khởi tạo, rồi có thể dừng VM bằng `gcloud compute instances stop footage-ollama --project=project-81161ad2-4ad2-43bd-8b1 --zone=asia-southeast1-c`. Không ghi token, khóa SSH hoặc credentials vào tài liệu hay Git.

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

Bộ 7 video cũ nằm trong `archive/demo-legacy/video-mau.zip`. Sau khi clone repo, chạy lệnh tương ứng từ thư mục gốc dự án để giải nén 7 tệp vào một thư mục riêng. Bộ 10 video mới nằm trong `demo-videos/video-demo-moi.zip` và được lưu bằng Git LFS; sau khi cài Git LFS, chạy `git lfs pull`, rồi giải nén ZIP để thử. Các video lẻ không được Git đồng bộ.

```sh
unzip -n archive/demo-legacy/video-mau.zip -d data/demo-inputs
```

```powershell
Expand-Archive -LiteralPath .\archive\demo-legacy\video-mau.zip -DestinationPath .\data\demo-inputs
```

Nếu đã có video giải nén từ trước, kiểm tra nội dung thư mục trước khi chạy lại. Với gói ZIP bàn giao đã nhận trước đây, video nằm trong `data/demo-inputs/`. Mỗi máy tạo kho SQLite và chỉ mục riêng khi nạp clip.

Trên máy phát triển, `demo-videos/` giữ bộ video mới được chọn. Các video demo cũ được lưu cục bộ trong `data/demo-videos-luu-tru-20261213/`; symlink trong `data/meva/` và `data/mot17/` đã được trỏ lại tới vị trí lưu trữ này. Các dữ liệu cục bộ này không có sẵn trong checkout mới. `data/local/` và các thư mục `library/` chứa video, database và kết quả do ứng dụng quản lý; không di chuyển thủ công các tệp bên trong.

Khi chọn clip để thử độc lập, đối chiếu cả sequence đã dùng trong các báo cáo lẫn checksum của file trong các kho hiện có. Một tên file khác không chứng minh video mới; checksum trùng xác nhận file giống hệt, còn checksum khác không loại trừ hai đoạn cùng nguồn hoặc chồng thời gian. Kiểm tra độ phân giải của file tải về, vì file xem trước có thể thấp hơn độ phân giải sequence được công bố.

1. Chạy app theo [README](../README.md#bắt-đầu) và mở **[Kho video](http://127.0.0.1:8765/#kho-video)**.
2. Bấm **Nạp video có sẵn**. Chọn tệp và điền **Khu vực**, **Mã camera**, **Tên camera** theo bảng. Để trống **Giờ bắt đầu ghi** cho bộ này. Mốc bằng chứng tính từ đầu từng đoạn trích.
3. Bấm **Nạp và xử lý** cho từng tệp. Kiểm tra cả 7 dòng báo **Sẵn sàng**. Worker xử lý lần lượt, có thể tiếp tục nạp khi một clip khác đang chạy.
4. Thử câu `Tìm người mặc áo đen ở đường phố và siêu thị`. Phạm vi phải gồm **M017** và **M012**. Thử thêm `Tìm người mặc áo trắng và váy xanh lá tại camera M017`, rồi mở thẻ để xem mốc bằng chứng.

| Tệp trong bộ 7 video cũ | Khu vực | Mã camera | Tên camera |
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

Ảnh chụp dưới đây là giao diện cũ đã xử lý xong 7 đoạn MEVA và MOT17. Trên giao diện hiện tại, nút mở form là **Nạp video có sẵn**; bấm tên một clip đã sẵn sàng để giới hạn truy vấn vào clip đó.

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

1. Mở [localhost:8765](http://127.0.0.1:8765), chọn **Kho video → Nạp video có sẵn**. Đặt khu vực `demo`, camera `MOT17-09` và chọn MP4. Giờ bắt đầu ghi là tùy chọn. Khi có giờ ghi, nhập ISO 8601 kèm múi giờ hoặc độ lệch UTC.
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
| `FOOTAGE_CAPTION_CONTEXT` | `crop` | Pilot upload tùy chọn. `scene_marked` gửi cùng frame có bbox xanh và crop mục tiêu tới VLM; hiện chỉ hỗ trợ `FOOTAGE_CAPTION_STYLE=free_target`. Không áp dụng cho live. |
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

## Demo camera trực tiếp

Mac của chủ dự án có thể chạy toàn bộ bằng `./scripts/demo.sh start`, dừng bằng `./scripts/demo.sh stop`, kiểm tra bằng `./scripts/demo.sh status`. [Hướng dẫn launcher, log và cách chạy thủ công](live-startup.md).

Một ứng dụng local: **Kho video** quản lý **Nạp video có sẵn** và **Thu trực tiếp**; **Tra cứu** cho chọn một nguồn hoặc cả hai, mặc định cả hai. Phiên live đã dừng vẫn ở trong kho sau restart. Cloud giữ dữ liệu live; kho upload hiện có vẫn local. Dùng Chrome trên Mac. [Hướng dẫn tự khởi động từng dịch vụ](live-startup.md) · [Spec 004](specs/004-live-camera-demo.md) · [Kế hoạch](../.claude/plans/live-camera-cloud-demo.md) · [Hành vi UI](live-camera-ux.md).

[Pilot video thật ngày 10/12](live-real-test-20261210.md) ghi trạng thái tại thời điểm thử, không đại diện trạng thái VPS hiện tại. Dùng `./scripts/demo.sh status` để kiểm tra trước; khi tự chạy thủ công, đồng bộ source như [hướng dẫn](live-startup.md). Có thể chạy `.venv/bin/python scripts/check-live.py` với URL backend và Ollama tương ứng để phân biệt thiếu cấu hình, cổng chưa nghe, timeout, thiếu API mới hoặc model; lệnh này không tự bật dịch vụ.

### Backend trên VPS

Backend live chạy cùng VPS với Ollama, chỉ lắng nghe loopback. Bản triển khai thử của phiên 09/12 nằm ở `~/footage-live/app`, môi trường `~/footage-live/venv`, DB/media tại `~/footage-live/runtime`. Không chép video, DB local hoặc credentials vào gói source. Các đường dẫn `~` trong đoạn này thuộc user SSH trên VPS.

Kiểm tra backend đã chạy trước khi khởi động thêm:

```sh
curl -f http://127.0.0.1:8771/api/live/config
curl -f http://127.0.0.1:11434/api/tags
```

Lệnh chạy trên VPS sau khi đã cài package từ checkout cần triển khai:

```sh
cd ~/footage-live/app
LIVE_ROLE=cloud \
LIVE_ROOT="$HOME/footage-live/runtime" \
FOOTAGE_ROOT="$HOME/footage-live/upload-placeholder" \
~/footage-live/venv/bin/python -m uvicorn footage_search.app:app \
  --host 127.0.0.1 --port 8771
```

`LIVE_ROLE=cloud` không chạy worker upload trên VPS. Backend gọi Ollama tại loopback mặc định, không yêu cầu YOLO hoặc E5 cho live BM25. Source mới phải được đồng bộ và tiến trình backend do mình quản lý được khởi động lại để nhận code mới; không restart Ollama hoặc VM chỉ vì đổi ứng dụng. Nếu tạo venv trên Ubuntu báo thiếu ensurepip, dùng package venv của hệ điều hành hoặc bootstrap pip chính thức trong venv; không cài vào Python hệ thống.

### Tunnel và ứng dụng trên Mac

Tái sử dụng tunnel Qwen nếu đã có. Khi cả cổng 11435 và 18771 chưa được dùng, có thể mở hai forward trong một phiên:

```sh
gcloud compute ssh footage-ollama \
  --project=project-81161ad2-4ad2-43bd-8b1 --zone=asia-southeast1-c \
  --tunnel-through-iap -- -N -o ExitOnForwardFailure=yes \
  -L 127.0.0.1:11435:127.0.0.1:11434 \
  -L 127.0.0.1:18771:127.0.0.1:8771
```

Nếu tunnel 11435 đã chạy, chỉ thêm forward 18771 trong phiên mới. Không đóng tunnel người khác đang dùng. Khi backend và tunnel hoạt động, trong thư mục dự án trên Mac:

```sh
export FOOTAGE_OLLAMA_URL=http://127.0.0.1:11435
export LIVE_BACKEND_URL=http://127.0.0.1:18771
export LIVE_ROOT="$PWD/data/live-demo"
.venv/bin/python -m uvicorn footage_search.app:app --host 127.0.0.1 --port 8765
```

Đây vẫn là app upload hiện tại; các biến live chỉ thêm tính năng camera. Không khởi động bản thứ hai trên cổng 8765 nếu app đang được dùng. Muốn tắt live trong lần chạy sau, bỏ `LIVE_BACKEND_URL`; không cần thay kho upload. Nếu có dùng `LIVE_BACKEND_TOKEN`, đặt cùng giá trị ở hai phía bằng môi trường, không lưu token vào Git.

### Dùng trong demo

1. Mở [Kho video](http://127.0.0.1:8765/#kho-video), chọn **Nạp video có sẵn** để upload hoặc **Thu trực tiếp** rồi nhập khu vực/mã camera.
2. Bấm **Kết nối camera**, cấp quyền khi trình duyệt hỏi. App hiển thị preview và bắt đầu phiên; không thu âm. Không mở camera chỉ bằng việc chọn nguồn.
3. Theo dõi thời gian đã thu, video cloud đã nhận và mốc dữ liệu sẵn sàng. Sang **Tra cứu** trong lúc camera vẫn thu, chọn Video đã nạp / Video thu trực tiếp / cả hai. Mỗi query dùng cùng điều kiện và bộ lọc cho các nguồn được chọn, giữ snapshot/version live, không tự cập nhật thẻ khi có dữ liệu mới.
4. Mở thẻ để xem ảnh và video đúng mốc. Có thể chọn **Xem video của phiên** để xem các đoạn đã lưu dù không có kết quả tìm.
5. **Dừng thu** trong Kho video tắt camera rồi hoàn tất phần đã nhận. Phiên được giữ trong kho để chọn xem/tra cứu sau; đổi tab hoặc checkbox không xóa phiên hoặc tự dừng camera. Xóa phiên chỉ sau thao tác xác nhận chủ động.

Lỗi live được hiển thị trong panel camera. Qwen/VPS hoặc toàn máy lỗi vẫn có thể ảnh hưởng cả hai chế độ. Dừng tác vụ live trước khi dùng upload để tránh tranh tài nguyên. Clip upload đã lập chỉ mục giúp chuyển demo nhanh, nhưng tra cứu hiện tại vẫn cần Qwen.

### Tài nguyên và giới hạn

| Biến | Mặc định | Vai trò |
| --- | --- | --- |
| `LIVE_CANDIDATE_RATE`, `LIVE_CANDIDATE_BURST` | `2`, `1` | Số crop/giây và burst được chọn trước encode/upload; khác FPS lấy mẫu camera |
| `LIVE_TRACK_REFRESH_MS` | `6000` | Cooldown caption cùng track; ưu tiên track chưa có lượt trước |
| `LIVE_SPOOL_MAX_BYTES` | `1000000000` | Trần raw spool local; giữ tới khi phiên đã ACK toàn bộ video cloud |
| `LIVE_MIN_FREE_BYTES` | `536870912` | Dung lượng dự phòng trên filesystem local/cloud trước ghi dữ liệu |
| `LIVE_CAPTION_MAX_JOBS`, `LIVE_CAPTION_MAX_BYTES` | `128`, `32000000` | Giới hạn queue và bộ nhớ caption, gồm phần đang chạy |
| `LIVE_CAPTION_TTL_SECONDS` | `30` | Tuổi job tối đa trước khi bắt đầu xử lý |
| `LIVE_MODEL_TIMEOUT_SECONDS` | `30` | Timeout request model riêng live; không thay default model upload |
| `LIVE_STOP_DEADLINE_SECONDS` | `15` | Thời gian chờ admitted jobs khi dừng; quá hạn thành partial |

Các giá trị là điểm khởi đầu demo, chưa chứng minh tối ưu cho 60 người. Khi spool/quota/free-space tới ngưỡng, app dừng thu và giữ phần chưa ACK; không tự xóa phiên cloud. Sau sự cố, kho hiển thị metadata phiên đã biết; xem/tra cứu được phần đã lưu và công bố trên cloud khi kết nối lại. Phần raw spool chưa ACK vẫn giữ trên Mac nhưng không tự replay hoặc tiếp tục thu lúc khởi động app; không coi phiên partial là video đã hoàn tất đầy đủ. Không hứa phục hồi frame phân tích chỉ nằm trong RAM.

VPS hiện có boot disk 30 GB; việc dừng VM giữ persistent disk nhưng xóa VM theo `autoDelete` có thể xóa kho live. Không coi việc xóa VM là cách kết thúc demo. Xem lại phiên cloud cần backend/VM hoạt động. GPU, disk và network có thể tính phí; không có retention tự xóa hoặc dung lượng miễn phí vô hạn.
