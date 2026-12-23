# Kiến trúc và luồng xử lý footage-search

[Chạy hệ thống](setup.md) · [Workflow phát triển](workflow.md) · [Spec MVP](specs/002-local-multi-camera-mvp.md) · [Spec caption và hybrid](specs/003-caption-and-hybrid-search.md)

App có hai luồng. **Nạp video** tạo một kho quan sát có mốc và ảnh bằng chứng. **Tra cứu** đọc kho đó để tìm và chấm các quan sát theo câu tiếng Việt. FastAPI phục vụ giao diện, API, ảnh và video. Worker chạy trong tiến trình app và xử lý clip lần lượt. Ollama là dịch vụ riêng, mặc định trên cùng máy.

```mermaid
flowchart TB
    accTitle: Các thành phần và dữ liệu đi qua chúng
    UI["Trình duyệt · Kho video, Tra cứu và Player"]
    UI -->|"HTTP · video và câu tìm"| API["FastAPI / Uvicorn"]
    API -->|"Metadata clip và job"| DB[("SQLite · clip, run, quan sát và index")]
    DB -->|"Job queued"| W["Worker · FFmpeg, YOLO11n và ByteTrack"]
    W -->|"Crop tại offset_ms"| V["Ollama · Qwen3-VL"]
    V -->|"Caption tiếng Anh"| W
    W -->|"Công bố run, caption và facts"| DB
    API -->|"Lưu video tải lên"| M[("Tệp cục bộ")]
    W -->|"Video chuẩn hóa, ảnh và khung track"| M
    API -->|"Lọc phạm vi và tra cứu"| S["Search · truy xuất, xác minh và xếp thẻ"]
    DB -->|"Đọc run đã công bố"| S
    S <-->|"Tách câu và chấm caption"| V
    S -->|"Thẻ, điều kiện và evidence_id"| API
    M -->|"Ảnh và byte range video"| API
    API -->|"Thẻ và media"| UI
```

| Tầng | Công cụ và trách nhiệm |
| --- | --- |
| Giao diện | HTML, CSS, JavaScript. Nạp clip, chọn bộ lọc, xem điểm khớp, mở ảnh và player. |
| HTTP và điều phối | FastAPI + Uvicorn. Nhận upload, quản lý vòng đời worker, cung cấp API và tệp media. |
| Video | FFmpeg chuyển mã H.264 ở **24 FPS**. OpenCV đọc frame từ bản đã chuẩn hóa. |
| Detection và tracking | Ultralytics **YOLO11n** phát hiện lớp người. **ByteTrack** giữ ID trong mỗi lần xử lý. Detector chạy mỗi bốn frame, tương đương **6 Hz**. |
| Sinh caption và chấm văn bản | Ollama chạy **Qwen3-VL 2B Instruct** theo mặc định. Worker gửi ảnh crop lúc nạp. Search gửi câu và caption dạng văn bản lúc tra cứu. |
| Kho và chỉ mục | SQLite WAL + FTS5/BM25, kèm tệp video, crop và khung track. Dense/hybrid dùng **multilingual-e5-small** trên CPU và cache vector trong SQLite. |
| Quan sát vận hành | Trace JSONL và số bước. Có thể ghi span OpenTelemetry khi tiến trình cấu hình provider. |

## Hợp đồng cho MVP local

### 1. Từ upload đến sẵn sàng

1. `POST /api/clips` nhận video, khu vực, camera và giờ ghi tùy chọn. Backend lưu nguồn vào `sources/`, thêm clip và tạo job `queued`, sau đó trả HTTP 202.
2. Worker giữ khóa ở cấp kho, lấy một job và chuẩn hóa video thành `runs/<run_id>/video.mp4`. Video này là đầu vào của detector và cũng là tệp player phát, nên cả hai dùng cùng timeline.
3. Trên mỗi frame được lấy mẫu, YOLO11n tìm bbox người. ByteTrack nối detection theo thời gian. Worker ghi bbox chuẩn hóa theo chiều rộng và chiều cao video vào `tracks.json`.
4. Worker sinh caption cho bbox đầu tiên của track và lấy mẫu tiếp theo khoảng cách cấu hình (mặc định 6 giây). Crop thu nhỏ tối đa 560 px và gửi cho Ollama. Bbox có thể chứa người khác, nên caption có thể gán nhầm đặc điểm.
5. Python tách facts, worker lưu media, chuẩn bị chỉ mục theo cấu hình và công bố lần xử lý trong SQLite. Search chỉ đọc `published_run`. Nếu chạy lại clip, lần đã công bố vẫn khả dụng cho tới khi lần mới sẵn sàng.

```mermaid
stateDiagram-v2
    accTitle: Vòng đời một lần xử lý clip
    [*] --> queued: Upload hoặc yêu cầu thử lại
    queued --> running: Worker nhận job
    running --> ready: Video, quan sát và index sẵn sàng
    running --> error: Lỗi hoặc phát hiện lần trước bị gián đoạn
    ready --> [*]: Run được công bố
    error --> [*]: Lưu thông tin lỗi
    note right of error
        Thử lại tạo run_id mới.
        Kho giữ lần đã công bố nếu có.
    end note
```

### 2. Dữ liệu được lưu ở đâu

Kho mặc định là `data/local` và có thể đổi bằng `FOOTAGE_ROOT`.

| Nơi lưu | Nội dung |
| --- | --- |
| `library.sqlite3` · `clips` | `clip_id`, khu vực, camera, đường dẫn nguồn, giờ bắt đầu ghi nếu biết và `published_run`. |
| `library.sqlite3` · `runs` | `run_id`, trạng thái, độ phủ, thông tin lỗi, thời lượng, cấu hình và thống kê xử lý. |
| `library.sqlite3` · `observations`, `caption_details` | `evidence_id`, `run_id`, `track_id`, `offset_ms`, caption tra cứu, caption thô, kiểu caption và facts. |
| `library.sqlite3` · index/cache | Bảng FTS5 cho từng dạng tài liệu. Cache vector lưu theo model, revision, loại và nội dung. |
| `sources/`, `runs/<run_id>/video.mp4` | Video tải lên và bản H.264 dùng để phân tích, phát và lấy ảnh theo mốc. |
| `runs/<run_id>/<evidence_id>.jpg`, `<evidence_id>.preview.jpg` | Crop dùng làm bằng chứng và ảnh preview cho giao diện. |
| `runs/<run_id>/tracks.json` | Danh sách mẫu bbox của từng track với offset chuẩn hóa theo timeline video phát. |
| `traces.jsonl` | Trace nạp và tra cứu. Mỗi dòng có ID, thời gian từng bước, số lượt model và các bộ đếm có sẵn. |

`track_id` chỉ có nghĩa trong một lần xử lý của một clip. Khóa gom thẻ là `(clip_id, run_id, track_id)`. `evidence_id` trỏ đến đúng **một quan sát**. `offset_ms` tính từ đầu video đã chuẩn hóa. Nếu có `recorded_at`, app cộng offset vào giờ bắt đầu ghi của clip để hiển thị và lọc theo giờ. Khi thiếu giờ ghi, vẫn mở theo offset trong clip.

Khi người dùng xác nhận xóa clip upload, API xóa các run, observations, chỉ mục BM25 và media riêng của clip; từ chối clip đang xử lý. Clip đang chờ được xóa trong transaction khóa ghi để worker không nhận đồng thời. Cache vector dùng chung theo nội dung và model không gắn riêng với clip nên không xóa theo clip. Phiên live dùng API xóa riêng của backend live.

### Khoanh vùng trên video đã nạp

`POST /api/search` nhận thêm trường tùy chọn `roi` gồm `run_id` và hình chữ nhật chuẩn hóa `left, top, right, bottom`. Gốc ở góc trên trái của hình video, mỗi trục tăng về bên phải hoặc phía dưới. Chỉ chấp nhận một nguồn upload xác định bằng `source_keys` hoặc `clip_id`. Ảnh `/media/clip-preview/{clip_id}?run=…` và yêu cầu tìm phải cùng lần công bố. Hình ngoài biên, rỗng hoặc nguồn không hợp lệ trả HTTP 422. Run không còn khớp trả HTTP 409. Bỏ trường này giữ nguyên tìm toàn cảnh, live và kết hợp nguồn.

Sau giao bộ lọc nguồn và thời gian, [search.py](../footage_search/search.py) đối chiếu từng quan sát với mẫu tracking đúng `run_id, track_id, offset_ms`. [visuals.py](../footage_search/visuals.py) dùng cùng lần đọc `tracks.json` để tính độ che và điểm `((left + right) / 2, bottom)` của khung người. Điểm nằm trên biên được tính trong vùng. Mất tọa độ hoặc nhiều điểm mâu thuẫn ở cùng mốc được tính vào nhóm thiếu bằng chứng. Chỉ quan sát trong vùng đi tiếp tới truy xuất, xác minh và gộp thẻ. Kiểm tra che khuất vẫn xét cả người khác ngoài vùng. Không nội suy vị trí cho tìm kiếm.

Phản hồi giữ `scope.roi`, `coverage.roi` gồm `total = inside + outside + unknown` theo **quan sát trước truy xuất**, và `roi_point` trên thẻ kết quả. Giao diện tính vị trí hiển thị theo phần video thực sau khi trừ viền đen. Chấm vàng chỉ hiện tại mốc gốc. Dòng thời gian gộp nút theo độ rộng hiển thị, tách theo nguồn và lần xử lý. Mỗi mốc trỏ về thẻ đã xếp hạng của chính nó. Các mốc khác của cùng track trong trình phát là ngữ cảnh, giữ nguyên kết luận ban đầu.

## Hợp đồng của pilot hybrid

### 3. Sinh caption và tách chunk

Prompt mặc định `free` tạo văn bản tiếng Anh tự do. Python nhận diện mệnh đề mặc, cầm hoặc mang, rồi chia thành các **fact ngoại hình**. Mỗi fact giữ `relation`, `description` và `excerpt`. Bộ tách lọc mô tả phủ định, mơ hồ hoặc vị trí nền khi văn bản thể hiện rõ. Model vẫn có thể hiểu sai ảnh hoặc gán nhầm quan hệ, nên quyết định khớp cần đối chiếu ảnh ở mốc.

Ví dụ một quan sát tại **8 giây** có caption `A person is wearing a blue striped jacket and carrying a black bag.`

| Chunk có thể truy xuất | Quan hệ | Bằng chứng |
| --- | --- | --- |
| `blue striped jacket` | `wearing` | Cùng `evidence_id` của quan sát tại 8 giây |
| `black bag` | `carrying` | Cùng `evidence_id` của quan sát tại 8 giây |

Chunk theo **đặc điểm** giúp từ khóa và vector tập trung vào mỗi vật, màu và quan hệ. Chế độ `whole` dùng nguyên trường caption; chế độ `chunk` dùng một tài liệu cho mỗi fact. Cả hai hợp ứng viên theo `evidence_id`. Với đầu ra `lines` và `json`, parser đọc cấu trúc trực tiếp rồi tạo caption tra cứu từ các facts. Khi parse định dạng lỗi, worker giữ được facts hợp lệ nếu có và thử parser tự do. Quan sát cũ thiếu cột facts được tách lại từ caption khi dùng.

### 4. Từ câu tiếng Việt đến ứng viên

```mermaid
flowchart TB
    accTitle: Các đường tra cứu và thứ tự xác minh
    Q["Câu tiếng Việt và bộ lọc"] --> S["Lọc clip, camera, giờ và run đã công bố"]
    S --> P["Qwen tách thành cặp điều kiện Việt–Anh"]
    P --> D{"Phương pháp"}
    D -->|"Exhaustive"| X["Qwen chấm toàn bộ caption theo lô 4"]
    D -->|"BM25"| B["FTS5 xếp theo từng điều kiện tiếng Anh"]
    D -->|"Dense"| E["E5 so cosine theo từng điều kiện"]
    D -->|"Hybrid"| H["Chạy BM25 và dense, hợp thứ hạng RRF"]
    B --> T["Shortlist mốc ứng viên"]
    E --> T
    H --> T
    T --> F["Quy tắc xác minh từng fact"]
    F --> V["Qwen đọc caption khi cần và còn ngân sách"]
    X --> R["Tính điểm theo mốc rồi chọn mốc tốt nhất mỗi track"]
    V --> R
    R --> O["Trả thẻ, trạng thái và mốc bằng chứng"]
```

1. Với yêu cầu một lượt từ UI, backend đọc khu vực, camera và giờ ghi ngay trong câu theo tên trong kho và các dạng thời gian hỗ trợ. Phạm vi lấy giao với bộ lọc thủ công, rồi lọc lần xử lý đã công bố. Nếu có dữ liệu để tìm, Qwen tách phần ngoại hình thành cặp điều kiện Việt–Anh. Một lớp ý định từ nhãn tiếng Việt bổ sung nhóm loại cặp và quan hệ mang cho truy xuất/xác minh, để phép dịch `cặp` thành `pair` không làm truy vấn trôi sang `a pair of pants`. Client gửi thời điểm địa phương để giải nghĩa “hôm qua” hoặc “hôm nay”.
2. **Exhaustive** là đường đối chứng. Qwen đọc tất cả caption trong phạm vi, theo lô tối đa bốn quan sát. Đường này không cần index retrieval, còn số lượt model tăng theo số quan sát.
3. **BM25** là mặc định thử nghiệm của app. Phương pháp này chuẩn hóa từ khóa tiếng Anh và dùng SQLite FTS5 để xếp mốc theo từng điều kiện. **Dense** nhúng caption/chunk và điều kiện tiếng Việt hoặc tiếng Anh, chuẩn hóa vector và so cosine trên phạm vi đã lọc. **Hybrid** kết hợp thứ hạng của hai nhánh bằng RRF. Mỗi vị trí đóng góp `1 / (60 + rank)`, sau khi giữ vị trí tốt nhất của mỗi mốc trong từng danh sách điều kiện.
4. Đường có truy xuất lấy shortlist rồi xác minh. Quy tắc xử lý ca đủ rõ theo vật, màu và quan hệ trên cùng fact. Trường hợp còn ngữ cảnh dùng được có thể gửi Qwen đọc caption tại chính mốc đó. Mặc định API giữ **50 mốc** và gửi tối đa **12 quan sát** cho Qwen xác minh. Truy vấn cặp dùng shortlist riêng tối đa **200 mốc** để giảm bỏ sót giữa các loại cặp; phạm vi lớn hơn mức này được báo là chưa đầy đủ. Benchmark 003/004 dùng shortlist **30** để so các cấu hình.
5. `POST /api/search` trả danh sách thẻ, phạm vi đã phân tích, cờ `verification_partial` khi phù hợp và `trace_id`. Debug cho phép xem điều kiện đã tách, shortlist và lý do theo `evidence_id`.

Model sinh **caption ảnh** lúc nạp và **kết luận có cấu trúc** lúc tìm. API dựng thẻ từ các kết luận này. Kết quả người dùng nhận là thẻ và đoạn bằng chứng, kèm trạng thái từng điều kiện.

### 5. Xếp thẻ và mở đúng mốc

| Trạng thái | Ý nghĩa |
| --- | --- |
| **Khớp** | Quan sát hỗ trợ vật, thuộc tính và quan hệ được hỏi. |
| **Không khớp** | Có bằng chứng trực tiếp về đặc điểm trái với điều kiện trên cùng đối tượng. |
| **Chưa xác minh** | Đặc điểm bị che, caption thiếu hoặc mốc chưa được xác minh đủ. |

Điểm thẻ là **số điều kiện khớp chia tổng điều kiện tại một quan sát**. Search chọn mốc tốt nhất trên mỗi track và xếp các thẻ theo tỷ lệ khớp, sau đó ưu tiên ít điều kiện trái hơn và dùng khóa ổn định để phân xử hòa. Ví dụ **áo xanh ở giây 4** và **túi đen ở giây 12** chỉ thành thẻ đủ nếu một mốc cụ thể có bằng chứng cho cả hai. Hai thuộc tính ở hai mốc riêng không được cộng điểm thành một lần khớp.

Khi bấm thẻ, UI lấy chi tiết theo `run_id` và `evidence_id`, mở video trước ảnh lớn với HTTP Range và tua đến `offset_ms`. Dải ảnh và player dùng đoạn liên tục của track chứa mốc bằng chứng. Khoảng mất dấu trên 500 ms tạo ranh giới kể cả khi ByteTrack dùng lại ID. Worker tách đoạn khi ghi track mới. Với clip cũ, API trả các khoảng theo dõi và giao diện chỉ giữ ảnh ngữ cảnh cùng khoảng với mốc gốc. Điểm và ảnh bằng chứng tra cứu thuộc một quan sát gốc. **Zoom theo người** dùng bbox khi có. Clip cũ có thể được lập chỉ mục lại để bổ sung khung.

![Trình phát bằng chứng thật của camera M012 tại 00:06 trên clip MOT17-12](images/evidence-real.jpg)

[Nguồn clip và ví dụ tra cứu](setup.md#nạp-bộ-7-video-demo-cho-nhóm).

## Giới hạn và cách kiểm tra

- Mốc lấy mẫu là bằng chứng rời rạc. Thuộc tính xuất hiện ngắn hoặc bị che có thể không đi vào caption.
- Khi search upload, bbox khác phủ từ 50% bbox mục tiêu tại cùng mốc dẫn đến unknown; ngưỡng này là heuristic, có thể bỏ sót nhầm người hoặc bỏ kết quả đúng. Thiếu tracking không tự loại kết quả, nhưng không chứng minh crop chỉ có người mục tiêu.
- Chất lượng truy vấn phụ thuộc vào tracking, crop, caption, việc giữ đủ nghĩa câu tiếng Việt và quá trình xác minh. Có thể xem một **mốc đã vào shortlist** mà vẫn **chưa có thẻ khớp đủ** nếu thiếu bằng chứng ở tầng sau.
- Phép đo **MEVA pilot 003** giữ exhaustive làm mặc định. Follow-up 004 đánh giá BM25 theo đặc điểm và `free_target` trên MOT17. Bản thử thủ công bật hai cấu hình này theo mặc định và lấy caption thưa hơn. Số đo 004 dùng khoảng 4 giây giữa hai caption cùng track. [Kết quả và giới hạn đo](benchmark-followup-004.md).

## Bố cục mã nguồn

| File | Sở hữu trách nhiệm |
| --- | --- |
| [app.py](../footage_search/app.py), [static/](../footage_search/static/) | API, upload, giao diện và media |
| [worker.py](../footage_search/worker.py), [visuals.py](../footage_search/visuals.py) | Video, detection/tracking, ảnh và công bố run |
| [models.py](../footage_search/models.py), [captions.py](../footage_search/captions.py) | Gọi Ollama, tách truy vấn, sinh caption và facts |
| [storage.py](../footage_search/storage.py) | SQLite, vòng đời job và lần xử lý đã công bố |
| [retrieval.py](../footage_search/retrieval.py), [search.py](../footage_search/search.py) | Chỉ mục, shortlist, xác minh, tính điểm và thẻ |
| [tracing.py](../footage_search/tracing.py), [benchmark-hybrid.py](../scripts/benchmark-hybrid.py) | Trace, phép đo và dashboard |
| [tests/](../tests/) | Fixture, kiểm thử API, media và ngữ nghĩa tra cứu |

## Camera trực tiếp trong cùng ứng dụng

[Spec 004](specs/004-live-camera-demo.md) bổ sung nguồn thu vào cùng app, không thay hợp đồng upload `clips/runs/published_run`. Kho video sở hữu hành động nạp/thu và lưu mục đã thu; Tra cứu chọn một nguồn hoặc cả hai. [Module live](../footage_search/live/) có local capture/pipeline và cloud store/scheduler/routes. Giao diện dùng chung ô tìm, thẻ và player, ánh xạ khác nhau theo loại nguồn.

Mac giữ webcam trong browser, raw stream tạm, một FFmpeg segmenter liên tục và detector/tracker lấy mẫu. Các blob MediaRecorder không được coi là MP4 riêng. FFmpeg đóng segment H.264 theo PTS; local upload theo sequence/checksum, cloud ACK sau atomic media write và metadata commit. Raw spool còn được giữ để replay sau crash cho tới khi mọi segment được ACK; các MP4 local đã ACK có thể dọn trước. Candidate được chọn theo rate budget và độ cũ/chưa có lượt, rồi mới encode crop và ảnh toàn cảnh để tránh tải 60 người ở mọi frame.

Crop live được gửi tới VLM ngay cả khi các bbox giao nhau. Metadata overlap không tự chứng minh thuộc tính thuộc người được theo dõi; khả năng gán nhầm vẫn còn.

Đường segment live chuẩn hóa theo PTS đầu vào sang video CFR 15 FPS, timebase 1/15, sai số lượng tử tối đa một frame; không để FFmpeg suy diễn timebase WebM 1/1000 thành CFR 1.000 FPS. Nguồn trên 15 FPS có thể bị giảm frame video lưu để về 15 FPS. Đây là nhịp video lưu/xem của demo; offset phân tích vẫn lấy từ PTS thực, không từ số frame đã phân tích. Mã hóa H.264 CRF26, maxrate 5 Mbps/buffer 10 Mbps, giới hạn kích thước 1280×720 và không upscale nguồn nhỏ hơn. Giới hạn bitrate là cấu hình encoder, không phải cam kết dung lượng mỗi segment. [Pilot phát hiện và kiểm chứng lỗi FPS](live-real-test-20261210.md).

VPS giữ `live.sqlite3`, media và candidate đã admitted trên filesystem của VPS. Queue caption giới hạn theo track, số job và byte, có TTL và refresh cooldown; dùng chung một hàng đợi FIFO cho các lượt gọi model. Truy vấn nhường lượt giữa các lần xác minh để camera có thể tiếp tục tạo mô tả. Candidate giữ ID ổn định khi retry, không thay timestamp bằng lúc model hoàn thành. Các job persisted được nạp lại sau restart; dữ liệu frame chưa admitted trong RAM không có cam kết phục hồi.

`media_uploaded_until_ms` khác `published_through_ms`: video đã lưu chưa phải bằng chứng đã phân tích. `live_windows` đóng liên tiếp sau khi admitted jobs kết thúc và media/index sẵn sàng. Observation chưa publish mang version 0; query chốt version và watermark trước parse/verify, chỉ đọc quan sát thuộc snapshot. Cửa sổ thiếu mẫu có skipped/reason, không suy ra đã kiểm tra mọi người. Tạo index trước publication, không giữ transaction chờ model.

Evidence mang `segment_seq`, `segment_start_ms`, `seek_ms`, bbox và offset toàn phiên. Player dùng offset đoạn để seek và offset phiên để hiển thị/overlay. Proxy media giữ `Range`, HTTP 206 và headers tương ứng để browser tua được. Timeline dùng các segment đã commit, gồm cả phần không có observation; không tạo một bản video dài mới chỉ để tìm kiếm.

Lỗi local/live backend được xử lý trong module live; có thể bỏ cấu hình live để dùng upload. Không yêu cầu một app backup riêng. Hai chế độ vẫn chung process local, tài nguyên Mac và Qwen/VPS, nên không cam kết chống lỗi toàn process/hạ tầng. Không chạy vòng xử lý nặng hoặc network blocking trên event loop HTTP; shutdown dừng task live có giới hạn và giữ spool chưa ACK.

## Danh mục và tra cứu hợp nhất

`GET /api/library` hợp metadata upload local và các phiên live cloud thành các mục có `source_key` dạng `upload:<clip_id>` hoặc `live:<session_id>`. Metadata live đã biết có cache local để mục trong kho không biến mất khi cloud ngừng kết nối; caption/index/embedding/media live vẫn giữ lâu dài trên VPS. Cache được đối chiếu lại khi kết nối, tránh hồi sinh phiên đã xóa. Trạng thái đang thu chỉ dựa vào capture đang chạy, không từ metadata tạo phiên cũ sau restart.

`POST /api/search` nhận `source_types` (upload/live, mặc định cả hai) và `source_keys` tùy chọn, giữ bộ lọc cũ. Phạm vi từ câu tiếng Việt và bộ lọc lấy giao trên danh mục hợp nhất. Trước parse điều kiện, local yêu cầu cloud chốt tất cả phiên được chọn trong một read snapshot; cùng bộ criteria được dùng cho hai nhánh và xếp hạng chung. Snapshot phiên giữ watermark của chính version đó, không dùng mốc mới hơn khi query đang chạy.

Khi cloud ngừng kết nối, tìm cả hai nguồn trả phần upload đã tìm cùng coverage/incomplete warning cho live. Chỉ tìm live báo không khả dụng rõ ràng. Legacy `clip_id` không namespaced tiếp tục chỉ video upload, tránh khớp nhầm ID phiên live. Backend protocol version 2 là điều kiện cho snapshot đa nguồn; backend cũ phải được đồng bộ source thủ công, không tự bật lại VM để cập nhật.

### Điều khiển vòng đời demo trên Mac

Launcher `scripts/demo.sh`/`demo.py` gọi GCP/SSH và quản lý process ngoài ứng dụng. App không gọi gcloud. Module `demo_runtime.py` chỉ bật API điều khiển local khi launcher truyền runtime ID/token; drain được truyền qua status camera hiện có, browser vẫn sở hữu MediaRecorder và gửi blob cuối qua đúng đường live. Ingress lease bắt đầu trước multipart parsing, ngăn ready sớm khi file chưa tới worker; request mới bị từ chối khi drain. Upload worker, cloud publication và dữ liệu cũ giữ hợp đồng hiện tại. [Spec LIVE-22/23](specs/004-live-camera-demo.md#7-launcher-mac-theo-lệnh-người-dùng).

### Triển khai hoàn toàn local trên máy partner

Backend profile `cloud` có thể chạy ở localhost cùng máy với app profile `local`; tên profile không quyết định vị trí triển khai. Ollama 11434, backend 8771 và app 8765 giữ cùng các ranh giới API như cấu hình VPS, nhưng lưu video/DB live trên ổ partner. Upload có thể chạy độc lập khi không đặt `LIVE_BACKEND_URL`. Unix/GCP lifecycle chỉ nằm trong launcher Mac tùy chọn, không là dependency import của app. [Hướng dẫn](partner-local-setup.md) · [Rà soát tương thích](partner-local-verification-20261210.md).

### Playback live toàn phiên và evidence shirtless

Segment vẫn là đơn vị ACK/lưu, còn player dùng MP4 concat-copy của prefix liên tục. `/video/manifest` pin cutoff và fingerprint; `/video` hỗ trợ Range/ETag, cache backend có FileLock/quota/TTL/lease; local gateway stream 256 KiB. UI không công khai ranh giới chunk. Query snapshot và video cutoff là hai ý nghĩa khác nhau: facts chỉ thuộc publication đã pin, video có thể bao gồm phần đã lưu nhưng chưa phân tích.

Trạng thái shirtless là evidence explicit về thân trên, không suy từ việc thiếu garment fact. `upper_body.py` dùng chung ở parse/facts/verification; bổ sung body fact lúc đọc caption legacy mà không ghi lại observation. [Điều tra và nghiệm thu](live-playback-tro2-fix-20261211.md).

Identity live dùng `(session, pipeline generation UUID, raw tracker ID)`, không reset theo độ trễ wall-clock giữa frame. Alias của ID legacy session/raw/timestamp chỉ áp dụng trên bản sao snapshot khi tìm và mở evidence; không ghi đè observation, không nối raw ID hoặc generation khác nhau.

`evidence_reviews` là annotation ảnh append-only có publication version, hash crop/scene, model và prompt version. Maintenance review dùng scene đánh dấu bbox cùng crop để xác nhận đúng mục tiêu; phiên tăng version, watermark giữ nguyên. `snapshot_at` chỉ đưa review đã công bố ở hoặc trước version vào facts đọc tại thời điểm đó; evidence API cũng tôn trọng version. Caption/facts/track gốc không đổi. Việc kiểm tra trang phục khi tìm chỉ tác động đến bằng chứng trong yêu cầu đó. [Hợp đồng LIVE-27/28 và kiểm chứng](live-shirtless-tracks-fix-20261211.md).

### Đo thời gian và hiển thị bằng chứng live

Ứng dụng đọc danh mục camera và kiểm tra kết nối song song. Sau khi cố định phiên bản nguồn, máy chủ chỉ dùng lại kết quả tách ngoại hình cho cùng URL, model và chuỗi mô tả trong tối đa 64 mục RAM. Mỗi lần tìm vẫn xét giờ, khu vực và phiên bản từng phiên từ đầu. `timings_ms` trên phản hồi tìm kiếm thống kê thời gian xác định phạm vi, tách câu và từng nhánh được chạy (`scope`, `parse`, `upload`, `live`). `source_coverage["live:<id>"].counts` có thể chứa số quan sát, ứng viên và lượt xác minh ảnh từ trace của riêng phiên đó. Tổng `elapsed_ms` bao gồm cả chi phí điều phối.

Khi có phiên bản tracking, trình duyệt tải song song bằng chứng và quỹ đạo. Video có thể bắt đầu mở ngay khi có URL. Ảnh đại diện kho lấy từ đoạn 0 khi thẻ vào vùng nhìn thấy. Ảnh toàn cảnh và video ở mốc kết quả có thể dùng bbox gốc đúng bằng chứng. Cách này giúp xem được mốc cũ chưa ghép được với quỹ đạo, nhưng không tạo dữ liệu liên tục. Xem [tiêu chí live](specs/004-live-camera-demo.md) và [kiểm tra trên năm video](live-audit-20261223.md).
