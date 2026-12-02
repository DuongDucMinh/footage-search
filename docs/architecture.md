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
4. Worker sinh caption cho bbox đầu tiên của track và lấy mẫu tiếp khi cách caption trước ít nhất **6 giây** theo cấu hình thử nghiệm mặc định. Crop được thu nhỏ nếu cạnh dài vượt **560 px**. Ollama nhận crop JPEG và sinh mô tả tiếng Anh dựa trên phần nhìn rõ.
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

1. Với yêu cầu một lượt từ UI, backend đọc khu vực, camera và giờ ghi ngay trong câu theo tên trong kho và các dạng thời gian hỗ trợ. Phạm vi lấy giao với bộ lọc thủ công, rồi lọc lần xử lý đã công bố. Nếu có dữ liệu để tìm, Qwen tách phần ngoại hình thành cặp điều kiện Việt–Anh. Client gửi thời điểm địa phương để giải nghĩa “hôm qua” hoặc “hôm nay”.
2. **Exhaustive** là đường đối chứng. Qwen đọc tất cả caption trong phạm vi, theo lô tối đa bốn quan sát. Đường này không cần index retrieval, còn số lượt model tăng theo số quan sát.
3. **BM25** là mặc định thử nghiệm của app. Phương pháp này chuẩn hóa từ khóa tiếng Anh và dùng SQLite FTS5 để xếp mốc theo từng điều kiện. **Dense** nhúng caption/chunk và điều kiện tiếng Việt hoặc tiếng Anh, chuẩn hóa vector và so cosine trên phạm vi đã lọc. **Hybrid** kết hợp thứ hạng của hai nhánh bằng RRF. Mỗi vị trí đóng góp `1 / (60 + rank)`, sau khi giữ vị trí tốt nhất của mỗi mốc trong từng danh sách điều kiện.
4. Đường có truy xuất lấy shortlist rồi xác minh. Quy tắc xử lý ca đủ rõ theo vật, màu và quan hệ trên cùng fact. Trường hợp còn ngữ cảnh dùng được có thể gửi Qwen đọc caption tại chính mốc đó. Mặc định API giữ **50 mốc** và gửi tối đa **12 quan sát** cho Qwen xác minh. Benchmark 003/004 dùng shortlist **30** để so các cấu hình.
5. `POST /api/search` trả danh sách thẻ, phạm vi đã phân tích, cờ `verification_partial` khi phù hợp và `trace_id`. Debug cho phép xem điều kiện đã tách, shortlist và lý do theo `evidence_id`.

Model sinh **caption ảnh** lúc nạp và **kết luận có cấu trúc** lúc tìm. API dựng thẻ từ các kết luận này. Kết quả người dùng nhận là thẻ và đoạn bằng chứng, kèm trạng thái từng điều kiện.

### 5. Xếp thẻ và mở đúng mốc

| Trạng thái | Ý nghĩa |
| --- | --- |
| **Khớp** | Quan sát hỗ trợ vật, thuộc tính và quan hệ được hỏi. |
| **Không khớp** | Có bằng chứng trực tiếp về đặc điểm trái với điều kiện trên cùng đối tượng. |
| **Chưa xác minh** | Đặc điểm bị che, caption thiếu hoặc mốc chưa được xác minh đủ. |

Điểm thẻ là **số điều kiện khớp chia tổng điều kiện tại một quan sát**. Search chọn mốc tốt nhất trên mỗi track và xếp các thẻ theo tỷ lệ khớp, sau đó ưu tiên ít điều kiện trái hơn và dùng khóa ổn định để phân xử hòa. Ví dụ **áo xanh ở giây 4** và **túi đen ở giây 12** chỉ thành thẻ đủ nếu một mốc cụ thể có bằng chứng cho cả hai. Hai thuộc tính ở hai mốc riêng không được cộng điểm thành một lần khớp.

Khi bấm thẻ, UI lấy chi tiết theo `run_id` và `evidence_id`, hiện ảnh lớn trước rồi mở video với HTTP Range và tua đến `offset_ms`. Dải ảnh và player dùng đoạn liên tục của track chứa mốc bằng chứng. Khoảng mất dấu trên 500 ms tạo ranh giới kể cả khi ByteTrack dùng lại ID. Worker áp dụng ranh giới khi ghi track mới và API áp dụng khi đọc bằng chứng của kho cũ. Điểm và ảnh bằng chứng tra cứu thuộc một quan sát gốc. **Zoom theo người** dùng bbox khi có. Clip cũ có thể được lập chỉ mục lại để bổ sung khung.

![Trình phát bằng chứng thật của camera M012 tại 00:06 trên clip MOT17-12](images/evidence-real.jpg)

[Nguồn clip và ví dụ tra cứu](setup.md#nạp-bộ-7-video-demo-cho-nhóm).

## Giới hạn và cách kiểm tra

- Mốc lấy mẫu là bằng chứng rời rạc. Thuộc tính xuất hiện ngắn hoặc bị che có thể không đi vào caption.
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
