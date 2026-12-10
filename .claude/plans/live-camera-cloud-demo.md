# Kế hoạch demo camera trực tiếp và lưu dữ liệu trên VPS

Ngày lập: 09/12/2026. Trạng thái: **đã triển khai Kho và tra cứu hai nguồn; pilot video thật trên VPS đã chạy**. Chủ phạm vi: người dùng; đầu mối điều phối: Project Manager. [Lượt điều chỉnh giao diện](../../docs/live-library-revision-20261209.md), [pilot ngày 10/12](../../docs/live-real-test-20261210.md), [kiểm chứng mới hơn và giới hạn TRO-1](../../docs/live-garment-ownership-tracking-audit-20261211.md). Trạng thái VM thay đổi theo phiên; xem `./scripts/demo.sh status`. Chưa nghiệm thu chất lượng lớp 60 người hoặc hiệu năng phiên 15 phút.

## 1. Kết quả cần đạt

Trên máy Mac của chủ dự án, mở webcam quay lớp khoảng 60 người, vừa thu vừa phân tích ngoại hình và cho phép tra cứu dữ liệu đã công bố. Mỗi kết quả mở được ảnh bằng chứng và video quanh đúng thời điểm. Video toàn phiên, bằng chứng và dữ liệu tra cứu được giữ trên cloud đến khi người dùng chủ động xóa.

| Nội dung | Quyết định từ cuộc trao đổi |
| --- | --- |
| Đầu vào | Hai chế độ: nạp file như hiện tại; webcam trực tiếp là luồng mới |
| Tác vụ | Tra cứu theo đặc điểm ngoại hình như hiện tại |
| Máy chạy demo | Mac của chủ dự án; một webcam, một phiên đang thu |
| Bối cảnh | Lớp khoảng 60 người; số người thấy rõ trong ảnh có thể ít hơn |
| Lấy mẫu | Chấp nhận bỏ frame phân tích để bám hình mới |
| Media | Giữ video nén toàn phiên và ảnh bằng chứng |
| Tra cứu | Chốt dữ liệu đến mốc sẵn sàng lúc nhận truy vấn; không tự bổ sung kết quả |
| Dừng | Tắt camera ngay; hoàn tất phần thu trước đó theo chính sách lấy mẫu |
| Lưu trữ | Cloud là nơi lưu lâu dài; được ghi tạm trên Mac |
| Retention | Không tự xóa dữ liệu cloud; người dùng chủ động xóa |
| Hạ tầng ưu tiên | Tận dụng VPS Google Cloud hiện có |
| Phương án dự phòng | Trong cùng ứng dụng, khi live hoạt động không tốt vẫn chuyển sang upload và tra cứu như hiện tại |

Chrome trên Mac là trình duyệt nghiệm thu đầu tiên; không thu âm. **Một ứng dụng: Kho video có Nạp video có sẵn / Thu trực tiếp; Tra cứu cho chọn video đã nạp, video thu trực tiếp hoặc cả hai (mặc định cả hai).** Phiên đã thu nằm lại trong kho và tra cứu được sau restart. Query có thể phủ nhiều phiên/clip theo bộ lọc, chốt snapshot live trước parse. Không tự di chuyển kho upload cũ lên VPS.

Quyết định phạm vi đã xác nhận ngày 09/12/2026: upload là phương án sử dụng khi live hoạt động không tốt; người dùng yêu cầu ưu tiên kế hoạch tích hợp ban đầu. Không đặt yêu cầu hai app, hai cổng local, hai môi trường Python hoặc hai bản chạy backup. Bảo vệ upload bằng ranh giới module, xử lý lỗi và regression test trong cùng sản phẩm.

Thời lượng chưa được chốt: dùng phiên 15 phút làm kịch bản nghiệm thu đầu và thử bền 30 phút; không đặt giới hạn tự dừng 15 phút trong sản phẩm. Giới hạn an toàn dựa vào dung lượng trống và hàng đợi tạm.

## 2. Hiện trạng đã đối chiếu

Khảo sát trên HEAD `79bf514` cùng working tree đang có nhiều thay đổi từ trước. Không coi các kết quả test trong báo cáo cũ là kiểm chứng cho tính năng mới.

| Nguồn sở hữu | Hiện trạng ảnh hưởng thiết kế |
| --- | --- |
| [worker.py](../../footage_search/worker.py) | Chuẩn hóa toàn clip, detector khoảng 6 Hz, gọi caption đồng bộ trong vòng lặp từng track; chỉ publish cuối clip |
| [storage.py](../../footage_search/storage.py) | SQLite WAL; `runs.status` chỉ có queued/running/ready/error; publish cùng lúc toàn bộ observations và `published_run` |
| [search.py](../../footage_search/search.py) | Scope lấy run đã publish; gom thẻ theo clip/run/track; offset dựa vào video đã chuẩn hóa |
| [retrieval.py](../../footage_search/retrieval.py) | Có BM25/FTS5, dense/hybrid; chuẩn bị index và thao tác retrieval hiện có đường ghi DB |
| [models.py](../../footage_search/models.py) | Caption, parse query và verification dùng Ollama; timeout request hiện có thể tới 180 giây |
| [app.py](../../footage_search/app.py) | Media dựa vào tệp `video.mp4` và điều kiện run ready; ảnh toàn cảnh có thể được trích khi người dùng mở |
| [app.js](../../footage_search/static/app.js) | Player giả định một video có duration hữu hạn và offset từ đầu clip |
| [Kiến trúc](../../docs/architecture.md) | Mac giữ app, detector và kho; VPS phục vụ Qwen qua SSH tunnel |

Kiểm tra read-only VPS ngày 09/12/2026 bằng `gcloud compute instances describe`: VM `footage-ollama`, zone `asia-southeast1-c`, trạng thái `TERMINATED`, cấu hình `g2-standard-4`, một GPU NVIDIA L4, boot persistent disk 30 GB. Boot disk hiện có `autoDelete=true` khi xóa VM. **30 GB là dung lượng cấp phát, không phải dung lượng còn trống.** Chưa kiểm tra filesystem, CPU/RAM trống hoặc Ollama trên máy đang dừng. Các cổng Mac 11435 và 8765 từ phép probe trả connection refused. Không bật VM, không mở tunnel, không restart dịch vụ.

## 3. Kiến trúc đề xuất

Giữ ứng dụng hiện tại trên Mac, bổ sung chế độ camera và module thu/detection/tracking live; đặt backend live, Qwen, DB và toàn bộ media live lâu dài trên VPS. Luồng nạp file tiếp tục dùng worker hiện có. Dùng một thư mục dữ liệu live riêng, ví dụ `/srv/footage-live`, không trộn vào model weights hay dữ liệu thí nghiệm cũ. SQLite cloud được mở bởi backend trên VPS qua filesystem của VPS, không mount DB qua SSHFS và không đồng bộ tệp SQLite đang ghi.

Sơ đồ dưới đây là thiết kế mới, không mô tả chức năng đã có:

```mermaid
flowchart TD
    accTitle: Đề xuất demo webcam với dữ liệu lâu dài trên VPS
    subgraph MAC[Mac của chủ dự án]
        UI[Một ứng dụng local 8765]
        OLD[Luồng upload hiện tại]
        OLDDB[(Kho local hiện tại)]
        UI -->|Nạp file| OLD
        OLD --> OLDDB
        CAM[Webcam trong trình duyệt]
        REC[Thu video nén]
        TMP[FFmpeg và thư mục tạm có giới hạn]
        DET[YOLO và ByteTrack]
        SEL[Chọn crop theo ngân sách]
        CAM --> REC --> TMP
        CAM -->|Frame lấy mẫu và timestamp| DET
        DET --> SEL
        UI -->|Bắt đầu hoặc dừng| CAM
    end
    subgraph VPS[VPS Google Cloud hiện có]
        API[Backend live]
        Q[Điều phối caption và query]
        VLM[Ollama Qwen]
        DB[(SQLite và FTS5)]
        MEDIA[(Video và ảnh bằng chứng)]
        PUB[Công bố cửa sổ dữ liệu]
        API --> Q --> VLM
        VLM -->|Caption và facts| PUB
        API --> MEDIA
        MEDIA -->|Media đã xác nhận| PUB
        PUB --> DB
        API -->|Tra cứu theo snapshot| DB
        DB -->|Bằng chứng đã công bố| API
        MEDIA -->|Ảnh và video| API
    end
    OLD -->|Tunnel Ollama hiện tại| VLM
    TMP -->|Segment video có thứ tự| API
    SEL -->|Crop, toàn cảnh, bbox và mốc| API
    UI <-->|API và media qua tunnel| API
```

Người dùng mở ứng dụng tại localhost:8765, chọn nạp file hoặc camera trực tiếp. Backend local bổ sung route live và proxy streaming media qua tunnel đến backend VPS; không mở public Ollama hay xây thêm hệ thống tài khoản cho demo. Backend live VPS gọi Ollama qua loopback. Đây là thành phần xử lý cloud bên trong cùng tính năng, không phải một app khác mà người dùng phải mở. Không cần thêm Supabase/Firebase ở lát cắt đầu.

Backend VPS không khởi động worker nạp file và không yêu cầu YOLO/MPS. Trong app Mac, tách logic live thành module và tác vụ nền có vòng đời riêng để caption không chặn HTTP hoặc worker upload. Tái sử dụng parser, facts, logic match/unknown, ranking và player hiện có qua adapter. Chỉ bổ sung cách chọn nguồn, ánh xạ thời gian và trạng thái live; không tạo thêm bộ thuật toán tìm kiếm độc lập.

### Giữ luồng upload sử dụng được khi live có vấn đề

| Thành phần | Cách tích hợp |
| --- | --- |
| Entry point và môi trường | Giữ `footage_search.app:app`, cổng 8765 và `.venv`; module live dự kiến trong `footage_search/live/` |
| UI | Cùng giao diện, thêm lựa chọn nguồn; handler/state live riêng, lỗi camera không làm hỏng form upload hoặc danh sách kết quả |
| Dữ liệu | Giữ kho upload và schema hiện có; DB/manifest live trên VPS, spool Mac riêng; không dùng worker lock upload cho live |
| Cấu hình | Thêm cấu hình live có thể bật/tắt, không ghi đè `FOOTAGE_ROOT` hoặc cấu hình model của upload |
| Khởi động | Chỉ khởi tạo tài nguyên camera khi dùng live; lỗi preflight/backend live được báo trong chế độ live, không chặn khởi động app hoặc nạp file |
| Tác vụ nền | Capture, detection và caption có stop/error handling riêng; không chạy vòng lặp nặng trong HTTP/event loop hoặc vòng worker upload |
| Dừng và cleanup | Chỉ dừng task/child process của phiên live; không dừng worker upload, tunnel Ollama hoặc restart VM/model |

Trước khi sửa, ghi baseline luồng upload → ingest → query → evidence và đối chiếu revision/diff đang có. Working tree dirty phải được bảo toàn. Không yêu cầu chuẩn bị một bản ứng dụng backup riêng hoặc cài môi trường thứ hai. Dùng regression test để kiểm tra hành vi upload sau từng điểm tích hợp.

Nếu shared helper cần hỗ trợ snapshot/offset live, ưu tiên adapter hoặc tham số tùy chọn có mặc định giữ hành vi upload; chỉ refactor phần cần thiết và chạy regression. Schema live và migration không chạy trên kho upload. Thêm cơ chế tắt live để xử lý trường hợp tính năng chưa ổn định mà không phải bỏ tính năng upload.

Chuyển về upload: dừng camera và ngừng nhận/gửi thêm job live, giải phóng detector; giữ spool chưa ACK để hoàn tất sau nếu cần, rồi chọn nạp file trong cùng app. Không bắt buộc đợi drain toàn bộ hàng đợi live. Đối với stop bình thường vẫn giữ quy trình flush/finalize ở phần 9; khi live lỗi có thể kết thúc phiên ở trạng thái partial để ưu tiên tiếp tục demo bằng upload.

Giới hạn: hai luồng dùng chung ứng dụng, Mac và Qwen/VPS. Bảo vệ lỗi dự kiến ở cấp module không cam kết chống được process toàn app crash, hết RAM toàn máy hoặc mất VPS/Ollama; request GPU đang chạy cũng không mặc nhiên hủy ngay. Demo ưu tiên một pipeline phân tích nặng tại một thời điểm. Không mở rộng thành dự án cô lập hạ tầng hoặc backup offline.

Chuẩn bị vài clip đã xử lý trong kho hiện tại để chuyển demo nhanh; vẫn kiểm tra nạp file mới qua pipeline cũ. Query hiện tại còn cần Qwen, không coi clip đã xử lý là chế độ tra cứu offline.

## 4. Thu video, định dạng và đồng bộ thời gian

Hướng thử đầu tiên là `getUserMedia` + `MediaRecorder` trong Chrome; một camera stream cho cả preview, ghi video và lấy mẫu ảnh. Phía Mac dùng FFmpeg nhận stream theo thứ tự để remux hoặc chuyển mã một lần sang các MP4 H.264 tự phát được, khoảng 2–4 giây/segment. Nếu codec nguồn phù hợp thì tránh encode lại; nếu cần encode thì thực hiện trên Mac và đo tải cùng detector.

Đây là cổng kiểm chứng sớm: blob từ `MediaRecorder` không mặc nhiên là MP4 độc lập; không upload mỗi blob rồi gán đuôi MP4. Giữ header/sequence của stream, thử decode khi recorder còn chạy, ép hoặc kiểm tra keyframe ở biên segment, đo phần dữ liệu bị FFmpeg buffer. `timeslice` không phải đồng hồ chính xác. Nếu browser stream không cho segment sẵn sàng đủ nhanh, chuyển adapter thu sang FFmpeg AVFoundation trên Mac; chỉ một thành phần sở hữu camera, giữ nguyên hợp đồng segment/frame phía sau. Không triển khai cả hai adapter trong MVP nếu adapter đầu đạt.

Các hợp đồng bắt buộc:

- Mỗi phiên có `session_id`, `started_at` có timezone và timebase đơn điệu. Frame lấy mẫu mang timestamp tại lúc lấy ảnh, không phải lúc upload hay lúc caption xong.
- Map timestamp lấy mẫu vào PTS video thực tế; kiểm tra độ lệch và drift. Không tính mốc bằng `số blob × timeslice`, hoặc dùng `số frame / FPS` khi đã bỏ frame phân tích.
- Manifest segment giữ `segment_id`, sequence, start/end PTS thực đo, codec, kích thước, checksum, trạng thái. Không giả định mọi segment dài đúng 2 giây.
- Bbox chuẩn hóa theo đúng kích thước ảnh nguồn. Ảnh toàn cảnh và crop phải từ cùng frame; preview có thể mirror nhưng bằng chứng và bbox dùng cùng hệ tọa độ không mirror.
- Mặc định thử capture 720p/15 FPS, video 1–2 Mbps; detector 4–6 Hz. So thêm 1080p khi áo/người ở hàng xa quá nhỏ. Đây là cấu hình thử mới, không đổi mặc định nạp file.
- Nhánh ghi giữ video toàn phiên ở cấu hình thu đã chọn; chỉ nhánh phân tích được thay frame cũ bằng frame mới. Không bỏ segment video vì caption quá tải.

## 5. Hợp đồng dữ liệu và công bố theo phần

Tạo các bảng live riêng, không đổi ý nghĩa `ready` của run nạp file. Adapter cung cấp dữ liệu tương đương observation cho search hiện tại.

| Nhóm dữ liệu đề xuất | Trường và ý nghĩa chính |
| --- | --- |
| `live_sessions` | Session/camera/area, giờ bắt đầu, trạng thái thu và xử lý, cấu hình, `published_through_ms`, `published_seq` |
| `live_segments` | Session/sequence, start/end PTS, checksum, byte size, đường dẫn và trạng thái commit |
| `live_windows` | Cửa sổ thời gian, số mẫu/candidate, admitted/completed/skipped/failed, lý do thiếu phủ, phiên bản publish |
| `live_observations` | Evidence ID, session, tracker epoch/track, offset, bbox, caption thô/facts, ảnh crop/toàn cảnh, version |
| FTS và metadata | Tài liệu chỉ mục theo evidence ID; cấu hình model/prompt, thống kê và trace gắn session |

Không reset tracker khi sang segment mới. Khóa track gồm session, tracker epoch và track ID; khi mất liên tục hoặc tracker restart thì tạo epoch/track mới. Không suy ra danh tính và không chuyển caption giữa hai track chỉ vì áo giống nhau.

### Mốc sẵn sàng

Chia thời gian thành cửa sổ ngắn, ban đầu thử 2 giây. Mỗi cửa sổ chốt danh sách quan sát được nhận vào caption theo ngân sách. Chỉ công bố sau khi:

1. Detection/tracking của các frame đã lấy mẫu trong cửa sổ đã kết thúc.
2. Các job đã nhận có kết quả hoặc trạng thái kết thúc rõ ràng: bị bỏ theo chính sách, timeout, lỗi. Job không xong không được tạo observation hợp lệ.
3. Crop, ảnh toàn cảnh và video phủ các observation thành công đã được VPS xác nhận lưu bền.
4. Caption, facts, observation và index cần dùng đã ghi xong; transaction cuối cập nhật publication/version.

`published_through_ms` chỉ tiến qua các cửa sổ đã đóng liên tiếp, không lấy `MAX(offset)` của caption vừa xong. Cửa sổ không có người vẫn được đóng. Cửa sổ có mẫu bỏ qua hoặc lỗi vẫn có thể kết thúc nhưng phải mang `coverage_partial`, số lượng và nguyên nhân; giao diện ghi rõ chỉ phân tích các mẫu đã chọn. Nếu thiếu segment video thì không tiến mốc sẵn sàng qua đoạn đó.

Mốc tăng không đồng nghĩa mọi người trước đó đã có caption. Với overload, ghi rõ track đang chờ lượt, crop quá mờ/nhỏ, frame bị thay, caption hết hạn hoặc lỗi. Không biến các trường hợp này thành bằng chứng phủ định. Không tự gắn caption của một frame mới vào mốc cũ.

Để tránh cửa sổ cũ thay đổi sau khi truy vấn đã chốt, không backfill kết quả caption đến trễ vào version đã đóng trong MVP. Nếu sau này cần backfill, phải tạo publication version mới và giữ snapshot cũ.

### Snapshot tra cứu

Tại lúc nhận query, backend chốt `published_seq` và `as_of_ms` cho tất cả phiên live đã chọn, trước parse điều kiện. Cùng bộ criteria được dùng để tìm upload và các phiên live, rồi xếp hạng chung. Mọi đường đọc quan sát/retrieval/cache/gallery giữ snapshot tương ứng; publication mới không lọt vào query đang chạy. Không giữ transaction SQLite mở trong thời gian chờ model hoặc truyền mạng.

Các helper BM25 hiện có đường ghi DB cần được bọc bằng adapter live hoặc bổ sung đường incremental riêng để không làm live writer chờ query dài. Không sửa cách publish/transaction của kho upload chỉ để phục vụ live. Soát cụ thể temp scope/FTS, idempotency tài liệu và hạn chế quan sát theo version. Dùng BM25 cho live MVP; embedding là tùy chọn sau pilot. Nếu bật dense/hybrid thì vector và cache cũng ở VPS, chỉ công bố sau khi vector cần dùng sẵn sàng.

## 6. Tối ưu cho lớp đông người

### 6.1 Ngân sách caption dựa trên phép đo

[Pilot 07/12](../../docs/benchmark-performance-local-20261207.md) ghi nhận trung vị khoảng 0,55–0,59 giây/crop trên VPS, nhưng chỉ bốn crop lặp, không có tải lớp 60 người và không đo caption cùng search. Không dùng làm cam kết hiện tại.

Minh họa năng lực tuần tự với 0,6 giây/crop: 60 crop cần khoảng 36 giây; nếu 60 track đều caption lại mỗi 6 giây thì phát sinh 10 request/giây, vượt khoảng 1,7 request/giây của ví dụ này. Chỉ tăng interval vẫn không xử lý được đợt track mới đồng loạt. Số track cũng không phải số người duy nhất.

Đo throughput thực tế cùng truy vấn; đặt admission rate ban đầu tối đa khoảng 60–70% năng lực caption đo được, sau đó hiệu chỉnh theo p95 và tuổi job. Đây là điểm khởi đầu thử nghiệm, không hardcode số crop/giây dựa vào pilot cũ.

### 6.2 Hàng đợi và chính sách chọn

| Thành phần | Chính sách ban đầu |
| --- | --- |
| Frame cho detector | Buffer latest-frame dung lượng một; detector/tracker chạy riêng khỏi caption, UI và recorder |
| Candidate từng track | Giữ crop gần nhất đủ chất lượng, tối đa một candidate đang chờ/track, có TTL và giới hạn tổng byte |
| Admission caption | Token bucket theo năng lực đo được; giới hạn cả số job đang chạy lẫn số đã nhận đang chờ |
| Công bằng | Ưu tiên track chưa có caption bằng aging/round robin; dành một phần ngân sách cho refresh, tránh track cũ bị đói |
| Chất lượng | Chọn crop đủ rõ trong khoảng ngắn, có tiêu chí kích thước/blur/che khuất; đợi crop tốt phải có hạn |
| Refresh | Chỉ caption lại khi có quan sát mới có ích hoặc đến chu kỳ refresh dài hơn đã đo; cooldown riêng cho live |
| Khi quá tải | Thay candidate chưa admitted bằng hình mới cùng track, giảm admission/nhịp detector nếu cần; ghi thống kê bỏ mẫu |
| Job quá hạn | Không để timeout 180 giây mặc định kéo lùi cả pipeline; live có deadline riêng, số retry hữu hạn |

Chốt ngưỡng crop trên mẫu đại diện trước khi tính coverage; không tăng ngưỡng để làm đẹp số liệu. Luôn chọn người gần camera sẽ bỏ đói hàng xa, nên chất lượng và tuổi chờ cùng tham gia ưu tiên. Người quá nhỏ hoặc bị che nhiều có thể chưa tra cứu được; cần hiển thị giới hạn này.

Không dùng lại nguyên caption cũ để tạo một observation ở mốc mới nếu chưa có bằng chứng mới được kiểm chứng. Refresh thưa hơn tạo ra khoảng thiếu bằng chứng, đặc biệt khi người vừa cầm hoặc bỏ đồ; lưu rõ đánh đổi. Không gộp bằng chứng hai thời điểm để khẳng định đồng thời.

Với ByteTrack, điều chỉnh timeout/buffer theo FPS phân tích thực tế, đo ID switch và đoạn đứt; không giảm detector xuống rất thấp chỉ để tăng FPS giao diện. Theo dõi track mới/giây để phát hiện tải caption tăng, nhưng không kết luận fragmentation chỉ từ số track.

### 6.3 Chia tài nguyên Qwen giữa caption và search

Backend VPS điều phối tất cả request live tới Ollama, không đẩy hàng trăm job vào queue nội bộ của Ollama. Ưu tiên parse/verify query ở ranh giới giữa các request, giới hạn lượt query liên tiếp để caption vẫn tiến. Request GPU đang chạy không mặc nhiên hủy/preempt được; deadline publication và timeout client không có nghĩa GPU đã rảnh. Theo dõi job còn chạy, không lập tức retry tạo bản trùng.

Giới hạn baseline live tối đa một request model đang chạy và queue admitted nhỏ; thử concurrency theo P0/P6 và kiểm tra lại khả năng dừng tác vụ. Scheduler này chỉ điều phối request live, không yêu cầu upload đi qua một dịch vụ mới. Khi chuyển sang upload thì ngừng gửi job live, kiểm tra request cũ và Qwen health; nếu Qwen bị treo thì báo đây là lỗi dependency chung. Giới hạn CPU/RAM/spool và theo dõi dung lượng VPS để live không làm cạn tài nguyên phục vụ app.

Giữ model hiện tại cho baseline; warm-up trước demo bằng dữ liệu giả lập, không gửi footage lớp trong bước khảo sát. Đo concurrency 1 trước, chỉ so concurrency 2 khi có headroom GPU và dịch vụ không được người khác dùng. Đổi cấu hình Ollama hoặc restart chỉ trong lượt triển khai được giao phù hợp; không tự restart để thử. Không mặc định batch nhiều người vào một ảnh vì có thể sai grounding.

BM25 giảm số quan sát phải xác minh; giữ logic match/unknown và ngân sách verification có thể kiểm tra. Cache parse query theo model/prompt/query đã chuẩn hóa; không cache nguyên kết quả live mà thiếu snapshot/version. Crop resize, token cap, detector khác, VLM khác hoặc embedding chỉ thử sau khi baseline chỉ ra nút thắt; không coi chúng đương nhiên nhanh hơn.

## 7. Lưu trữ, upload và dung lượng

VPS là nơi giữ DB, FTS, caption/facts, ảnh crop/toàn cảnh/preview, video segment và manifest. Mac giữ RAM, cache ngắn và spool upload có giới hạn; không giữ bản kho live lâu dài.

- Mỗi segment/ảnh có ID ổn định và checksum. Upload theo sequence, retry cùng ID không tạo bản trùng; khác nội dung cùng ID phải báo lỗi.
- VPS ghi tệp tạm, kiểm tra checksum/độ dài, flush và atomic rename trước khi commit manifest rồi trả ACK. Retry sau crash có thể nhận ACK cho dữ liệu đã commit.
- Chỉ xóa bản tạm Mac sau ACK phù hợp và sau khi các tác vụ local cần nó đã dùng xong. Có thể giữ journal metadata phục hồi ngắn; không coi ACK HTTP trước khi lưu xong là đã an toàn.
- Spool Mac có giới hạn byte và thời gian; thử ban đầu 1 GB hoặc 10 phút ở bitrate dự kiến, điều kiện nào đến trước. Gần đầy thì báo lỗi và dừng thu có kiểm soát, giữ dữ liệu chưa ACK; không xóa phần chưa gửi để tiếp tục quay.
- Có kiểm tra dung lượng VPS trước và trong phiên. Khi hết ngưỡng dự phòng thì dừng nhận dữ liệu mới và dừng camera; không tự xóa phiên cũ. Ngưỡng cuối lấy theo dung lượng thực đo, dự phòng thêm hệ điều hành, model và WAL.
- Wi-Fi lớp hoặc tunnel hỏng: giữ phần thu trong spool giới hạn và retry; giao diện không tiếp tục tăng mốc cloud-ready. Sự cố không được âm thầm chuyển thành kho local lâu dài.

Ước tính chỉ riêng video nén theo bitrate cấu hình, chưa gồm ảnh/DB/overhead:

| Thời lượng | 1 Mbps | 2 Mbps |
| --- | ---: | ---: |
| 15 phút | 112,5 MB | 225 MB |
| 30 phút | 225 MB | 450 MB |
| 60 phút | 450 MB | 900 MB |

Ảnh có thể đáng kể khi caption nhiều; đo `byte/observation`, số observations/phút và tốc độ tăng DB/FTS/WAL. Không lưu ảnh cho mọi frame. Không giữ thêm bản video nguồn và bản chuẩn hóa lâu dài nếu canonical segments đã đủ phục hồi/phát lại.

Trước demo phải đo dung lượng filesystem VPS thực tế. Boot disk 30 GB chia sẻ với OS/model và bị xóa nếu xóa VM theo cấu hình hiện tại; không dùng thao tác xóa VM làm cách dừng demo. Disk đầy hoặc muốn tách vòng đời dữ liệu thì đề xuất persistent data disk riêng hoặc object storage, kèm chi phí, trước khi provisioning. Dừng VM khác với xóa VM; xem lại dữ liệu cần VM/backend hoạt động.

Chức năng xóa phiên phải do người dùng chủ động chọn, chặn tác vụ đang ghi, xóa media/observations/index liên quan theo journal có thể retry và thông báo khi xong. Retention không tự đặt TTL. Dữ liệu tạm đã ACK được dọn tự động, tách khỏi hành vi xóa dữ liệu cloud.

## 8. Phát bằng chứng trong khi đang thu

Không dùng tệp MP4 đang mở chưa finalize để phục vụ player hiện tại. Với evidence tại offset `t`, API trả đoạn đã đóng, start offset của đoạn và `seek_ms = t - segment_start_ms`. Giao diện hiển thị thời gian toàn phiên nhưng seek và bbox overlay dùng ánh xạ đúng về đoạn phát.

MVP cung cấp player cho một đoạn quanh evidence, ghép/remux từ segment đã commit nếu cần vượt biên; dùng cửa sổ thử trước 3 giây và sau tối đa 3 giây. Gần đầu phiên thì cắt phần trước; gần mốc sẵn sàng chỉ phát đến phần đã sẵn sàng, không chờ dữ liệu tương lai. Việc tạo đoạn xem không được gọi lại VLM hoặc cản recorder; giới hạn job/cache và tránh tạo bản dài mới cho mỗi click.

Không bắt buộc gộp toàn phiên thành một MP4 khi dừng. Manifest và segments giữ toàn phiên để xem lại; có điều khiển chọn mốc trong phiên và chuyển đoạn, không giới hạn việc xem lại chỉ ở các kết quả tìm. Segment và evidence không reset ID người theo biên video. Overlay chỉ vẽ khi có mẫu track đủ gần, giữ quy tắc gap hiện tại và kiểm tra ở biên đoạn.

Ảnh toàn cảnh được lưu sẵn cùng crop để không phụ thuộc trích ảnh từ tệp video toàn phiên mỗi lần mở. Giữ cảnh báo unknown khi áo/quần/đồ mang bị che, và không gắn vật trên bàn cho người ngồi cạnh chỉ vì cùng bbox.

## 9. API và giao diện dự kiến

Tên endpoint là đề xuất; chốt trong spec trước khi code. Các URL remote được local proxy để UI không phải biết host VPS.

| API | Trách nhiệm |
| --- | --- |
| `GET /api/library` | Danh mục gộp, namespace nguồn, metadata bền của video đã thu và trạng thái nguồn |
| `POST /api/search` | Chọn upload/live/cả hai, source_keys và bộ lọc chung; cùng criteria, đóng băng live trước parse, coverage rõ khi thiếu nguồn |
| `POST /api/live/sessions` | Preflight, tạo phiên và cấu hình, trả ID và timebase |
| `PUT /api/live/sessions/{id}/segments/{seq}` | Nhận media idempotent và ACK sau commit |
| `POST /api/live/sessions/{id}/candidates` | Nhận crop/toàn cảnh/bbox/timestamp cùng ID, admission có giới hạn |
| `GET /api/live/sessions/{id}` | Trạng thái thu/upload/analysis, mốc publish, version và coverage |
| `POST /api/live/sessions/{id}/search` | Ghi snapshot lúc nhận, tái sử dụng search semantics và trả `as_of` |
| `GET /api/live/sessions/{id}/evidence/{evidence_id}` | Bằng chứng, ánh xạ offset, ảnh/video/track tại snapshot |
| `GET /api/live/sessions/{id}/timeline` | Mốc/segment đã lưu để xem lại toàn phiên |
| `POST /api/live/sessions/{id}/stop` | Idempotent; ghi mốc dừng, finalize và hoàn tất hữu hạn |
| `DELETE /api/live/sessions/{id}` | Xóa chủ động theo trạng thái, xác nhận kết quả |

Kho video có hai hành động **Nạp video có sẵn** / **Thu trực tiếp**, chứa camera preview và điều khiển thu. Thẻ live đã kết thúc nằm cùng danh sách kho với clip upload, có nhãn nguồn/trạng thái và thao tác xem/tra cứu. Tra cứu dùng hai checkbox nguồn độc lập mặc định cả hai; giữ cùng ô tìm, bộ lọc, danh sách và player. Hiển thị mốc sẵn sàng và thiếu phủ theo nguồn; không đặt controls mở camera ở tab Tra cứu.

Khi live lỗi, thông báo nằm trong phần camera hoặc trạng thái nguồn live; upload vẫn dùng trong cùng giao diện. Đổi tab Kho → Tra cứu hoặc đổi checkbox không tự dừng camera. Người dùng chủ động dừng bằng nút rõ ràng, có chỉ báo đang thu và đường quay về controls. Chuyển nguồn không xóa phiên. Cơ chế bật/tắt live là công cụ khắc phục của cùng app.

Kết quả ghi rõ phạm vi, ví dụ: “Tra cứu dữ liệu đã sẵn sàng đến 09:15:22”. Camera tiếp tục chạy không thay thẻ cũ. Chưa có dữ liệu thì báo đang chuẩn bị; có dữ liệu nhưng không khớp thì báo không tìm thấy trong phần đã tra cứu; dữ liệu thiếu phủ không được trình bày như đã kiểm tra toàn bộ lớp.

Dừng camera ở phía trình duyệt ngay, không chờ round trip VPS; gửi blob cuối rồi finalize recorder/segment. Sau khi upload cuối và các job admitted được xử lý hoặc kết thúc theo deadline, phiên thành stopped hoặc stopped_partial. Không tạo lại hàng đợi mọi candidate đã từng bị bỏ chỉ vì người dùng bấm dừng. Refresh trang/đóng tab là gián đoạn có thể phục hồi phần đã lưu; không hứa tiếp tục thu qua reload trong demo.

## 10. Các bước triển khai và đầu ra

Các vai trò dưới đây là trách nhiệm khi triển khai sau này, không phải yêu cầu mở nhiều agent hoặc thay đổi code trong lượt này. Ưu tiên làm tuần tự trên các hợp đồng chung.

| Bước | Chủ trách nhiệm, phạm vi file dự kiến | Đầu ra và điều kiện đi tiếp | Phụ thuộc / AC |
| --- | --- | --- | --- |
| P0 · Baseline và đo giả định | SE/SRE; script pilot tách kho và số đo ngoài Git | Kiểm tra upload → ingest → query → evidence hiện tại; kiểm tra VM/disk/tunnel, đo model và codec/PTS trên Mac, chốt ngân sách | Đầu tiên; LIVE-02/09/11 |
| P1 · Chốt hợp đồng bằng fixture | PM/SE; spec, module live trong app hiện tại, fixture/store live | Cửa sổ/version, schema, stop/retry và scope; thêm live không đổi hợp đồng upload, lỗi live config không chặn app | P0 đủ kết luận; LIVE-03/04/07/13 |
| P2 · Thu và lưu video toàn phiên | SE; capture/media live, route local/remote, static hiện tại | Chọn camera trong cùng app → segment tạm → VPS ACK → xem lại khi đang thu; chưa cần model thật | P1; LIVE-01/02/05/06/08 |
| P3 · Phân tích liên tục và publish | SE; detector adapter, scheduler/live worker/store; tái sử dụng models/captions/retrieval | Detection không chờ VLM; chọn crop công bằng, queue giới hạn; publish khi media/index/DB sẵn sàng; lỗi live không dừng worker upload | P2 và P0; LIVE-03/07/09/10/14 |
| P4 · Kho và tra cứu hợp nhất | SE/UI; catalog, snapshot và criteria adapter, player | Kho có nạp/thu và giữ phiên đã kết thúc; Tra cứu upload/live/cả hai cùng bộ lọc, khóa snapshot và mở đúng media theo namespace | P3; LIVE-04/05/10/15/16/17/18/19/20 |
| P5 · Dừng, lỗi và xóa | SE; live lifecycle/journal/cleanup, UI trạng thái và tắt live | Stop/flush cuối, lỗi mạng/disk/retry không trùng; live lỗi vẫn dùng upload trong cùng app; xóa đúng phiên | P2–P4; LIVE-06/07/08/12/13/14/15 |
| P6 · Tối ưu theo lớp đông | SE/SRE; cấu hình live riêng và benchmark | So ngân sách/concurrency/độ phân giải trên cùng đầu vào; chất lượng đạt rồi mới chọn cấu hình demo | P3–P5; LIVE-09/10/11 |
| P7 · Nghiệm thu và diễn tập | QA/PM; tests, README/setup/architecture và báo cáo | Kiểm thử tự động, Chrome thật, phiên 15 phút và thử bền, diễn tập Wi-Fi lớp; ghi verdict theo từng AC | P6; toàn bộ AC |

Ước lượng sơ bộ cho một người quen codebase: khoảng **7–10 ngày làm việc**, gồm pilot, tích hợp và kiểm chứng. Đây là ước lượng lập kế hoạch, chưa phải lịch cam kết; codec/timebase và chất lượng người hàng xa có thể làm đổi công sức. Mốc có thể demo đầu tiên là sau P4, nhưng chưa bàn giao trước khi stop, phục hồi và chuyển về upload ở P5 đạt. Kiểm tra baseline upload trước sửa và chạy regression ở các điểm tích hợp.

Tài liệu sau khi có triển khai: tạo spec live với AC bên dưới; cập nhật architecture cho hai đường ingest và cloud ownership; thêm hướng dẫn vận hành/preflight/dừng đúng trong setup; cập nhật project milestone với bằng chứng. Không sửa nội dung nghiên cứu hoặc mặc định ingest cũ để phục vụ live.

## 11. Tiêu chí nghiệm thu

Ngưỡng hiệu năng bên dưới là **mục tiêu đề xuất**, chưa được đo hoặc người dùng cam kết chấp nhận. Sau P0 ghi baseline và ngưỡng chốt, không tự nới để tuyên bố đạt.

| ID | Thiết lập, hành động và kết quả phải kiểm chứng |
| --- | --- |
| LIVE-01 | Trên Mac/Chrome, mở camera, thấy preview, tạo một phiên; camera bị từ chối hoặc bận phải báo rõ, không tạo phiên giả đang thu. Luồng nạp file cũ vẫn qua test hiện có. |
| LIVE-02 | Thu clip test có đồng hồ/mốc biết trước, bỏ nhiều frame phân tích; video toàn phiên vẫn giữ timeline thu, các segment phủ liên tục trong trường hợp không lỗi, không lấy số frame phân tích để tính offset. |
| LIVE-03 | Cố tình làm caption/ảnh/index của cửa sổ trước chậm hoặc upload segment thất bại: mốc ready không nhảy qua; job timeout/skipped phải kết thúc có lý do và coverage_partial. Cửa sổ không có người vẫn tiến. |
| LIVE-04 | Bắt đầu query tại version N, publish N+1 khi parse/verify còn chạy: kết quả và gallery từ snapshot N; truy vấn mới mới dùng N+1; không giữ DB transaction chờ model. |
| LIVE-05 | Evidence ở đầu/cuối và hai bên biên segment: ảnh đúng người, bbox đúng tọa độ, video seek đúng mốc; mục tiêu sai lệch tối đa 250 ms và không drift tăng sau 15 phút; mở khi camera vẫn thu. |
| LIVE-06 | Bấm dừng khi upload/caption đang chạy: mục tiêu tắt camera trong 1 giây trên trình duyệt, giữ blob cuối; phần đã admitted kết thúc hữu hạn, trạng thái partial nếu lỗi, query tiếp được dữ liệu đã công bố. |
| LIVE-07 | Gửi lại segment/candidate sau mất ACK hoặc crash: không nhân đôi media, observation và FTS. Mất tunnel không tăng ready giả, khôi phục tiếp phần có thể xác minh. |
| LIVE-08 | Cloud giữ đủ video/ảnh/DB sau dọn tạm Mac và restart backend; chỉ xóa tạm đã ACK. Spool/disk tới ngưỡng thì dừng thu có thông báo và giữ phần chưa ACK, không tự xóa phiên cũ. |
| LIVE-09 | Fixture mô phỏng 60 track và caption chậm: queue/RAM có giới hạn, mỗi track có tối đa một candidate chờ, track đủ điều kiện không bị bỏ đói trong nhóm tiếp tục nhìn thấy; track ID không reset ở segment. |
| LIVE-10 | Dùng lại ca hai thuộc tính rời mốc và đồ nền: không gộp thành match đồng thời, không chuyển caption giữa người; crop mờ/áo bị che vẫn unknown, không thành mismatch. |
| LIVE-11 | Cảnh lớp đại diện: đo riêng p50/p95 độ trễ publish, thời gian lần đầu có caption/track, độ phủ, query và tài nguyên. Mục tiêu đầu: p95 lag ready ≤15 giây sau warm-up khi kết nối ổn định, không tăng dần trong 15 phút; p95 query ≤10 giây. Không suy ra đã caption đủ 60 người từ hai số này. |
| LIVE-12 | Xóa phiên được chọn: không ảnh hưởng kho cũ hoặc phiên khác, xóa cả media và tài liệu index liên quan; gián đoạn xóa có thể retry và thông báo đúng trạng thái. |
| LIVE-13 | Tắt live bằng cấu hình hoặc làm backend/preflight live không khả dụng: ứng dụng hiện tại vẫn khởi động, nạp file, xử lý, tra cứu và mở bằng chứng. Không yêu cầu app/venv thứ hai, không migrate kho upload sang schema live. Model upload được giả lập khỏe trong fixture và dùng Qwen khỏe khi nghiệm thu thật. |
| LIVE-14 | Gây lỗi dự kiến tại recorder, tác vụ live, DB live hoặc upload segment: lỗi được xử lý trong live, không thoát toàn app hoặc dừng worker upload. Ngừng admission/retry live, xác nhận Qwen khỏe rồi thực hiện upload mới → ingest → query → evidence trong cùng app. Không dùng kill toàn app làm ca có thể tiếp tục mà không restart. |
| LIVE-15 | Trong một giao diện chuyển nguồn từ live sang upload sau khi live hoạt động không tốt: form upload, bộ lọc, thẻ và player dùng đúng nguồn, không giữ nhầm session/snapshot/media live. Không cần checkout/cài lại; đo thời gian dừng tác vụ và chờ tài nguyên Qwen còn chạy. |
| LIVE-16 | Từ Kho video chọn Nạp file hoặc Thu trực tiếp. Dừng thu rồi reload/restart: phiên vẫn ở kho với origin/time/status, xem và tra cứu lại được khi cloud khả dụng. Đi sang Tra cứu trong lúc đang thu không tự tắt camera. |
| LIVE-17 | Tra cứu mặc định chọn cả hai checkbox. Upload-only, live-only và both đều chỉ trả đúng phạm vi; không chọn nguồn trả422/validation. Thay nguồn khi request cũ đang chạy không để response cũ ghi đè. |
| LIVE-18 | Fixture upload và hai phiên live dùng chung criteria được parse một lần; trả cả hai nguồn và xếp hạng nhất quán. Cố tình publish N+1 trong parse: mọi live session giữ snapshot N đã chốt. Cùng ID thô không gộp sai nguồn. |
| LIVE-19 | Bộ lọc khu vực/camera/video/giờ và phạm vi nói trong câu lấy giao trên danh mục hợp nhất. Chọn một source_key chỉ tìm đúng video đó; live đã kết thúc không cần nạp lại để tìm. |
| LIVE-20 | Cloud không khả dụng: kho vẫn hiển thị metadata live đã biết với trạng thái mất kết nối; both trả upload + cảnh báo phần live chưa tìm, live-only báo503 rõ. Không hiển thị “không tìm thấy trên cả kho” khi chưa tìm được nguồn live. Kết nối lại đối chiếu xóa/cache đúng. |
| LIVE-21 | Sau bàn giao này app/tunnel/backend/VPS dừng; app không tự khởi động VM; launcher chỉ bật khi người dùng gọi start (LIVE-22). Preflight thông báo đúng nhóm thiếu config/kết nối/backend/model và có hướng dẫn khởi động thủ công. Chỉ5ID synthetic đã xác minh được dọn; video/spool TRO-1 của người dùng được bảo toàn. |
| LIVE-22 | Người dùng chạy một lệnh bật VM/backend/tunnel/app; preflight/log đầy đủ; start lặp không tạo trùng; startup lỗi rollback chỉ tài nguyên vừa tạo, giữ VM đã chạy từ trước. |
| LIVE-23 | Một lệnh stop đặt drain flag có auth; UI flush blob cuối; ASGI theo dõi cả upload chưa parse; chỉ teardown khi media/upload hoàn tất. PID/PGID identity được kiểm tra; timeout không cắt app/tunnel/VM, stop lặp an toàn, không xóa dữ liệu. |
| LIVE-24 | Partner Windows/macOS/Linux chạy upload không phụ thuộc live/VPS; tùy chọn backend live cùng máy với roots tách biệt. Hướng dẫn OS đầy đủ, test không nhập Unix launcher trên Windows và manifest đủ image fixture dependencies; phân biệt source/fixture với native/hardware chưa đo. |
| LIVE-25 | Live phát bằng một MP4 snapshot Range, native seek toàn phiên xuyên segment; cache/proxy có giới hạn, thiếu đoạn báo lỗi, không xóa media gốc. |
| LIVE-26 | Shirtless query/caption explicit được bảo toàn; unknown không suy từ thiếu áo; fixture hai session BM25/exhaustive và đối chiếu TRO-2 readonly trước/sau sửa. |

Đo thêm thời gian từ evidence đã chụp đến publication theo mẫu số observation thành công, và tỷ lệ skipped/failed trên toàn candidate/admitted. Không chỉ báo latency của số ít job thành công. Mốc ready là độ tươi của dữ liệu đã chọn, không phải thời gian mọi người lần đầu được phân tích.

Chất lượng lớp: chọn trước một nhóm người nhìn rõ ở gần/giữa/xa và các truy vấn về áo, màu, balô khi thấy được. Ghi số người trong nhóm có bằng chứng dùng được trong 30/60 giây, số không có, nguyên nhân, false match và tỷ lệ mở đúng bằng chứng. Mục tiêu thử đầu là ≥80% nhóm nhìn rõ có bằng chứng trong 60 giây; không dùng detector track làm ground truth người và không đồng nhất nhóm thử với cả 60 người. Chốt nhóm và ngưỡng với PM trước P6, giữ cùng nhóm khi so cấu hình.

## 12. Kế hoạch đo và kiểm tra

1. Fixture không dùng footage thật: đồng hồ giả, synthetic segments, model delay/error, 0/1/60 track; kiểm tra timeline/version/fairness/retry. Test đi qua API và publisher thực, không chỉ mirror scheduler.
2. Đầu vào đại diện hợp lệ: một cảnh ít người và một cảnh đông người, phát vào adapter với tốc độ thời gian thực. Đo cả Qwen lạnh và nóng; lưu cấu hình, model tag, GPU use, request counts và phân bố latency. Footage, crop và caption thật ở ngoài Git.
3. So cấu hình có kiểm soát: detector 4/6 Hz, capture 720p/1080p, admission/refresh, concurrency 1/2 nếu phù hợp. Chỉ đổi một nhóm tham số mỗi lượt, đo chung chất lượng và tốc độ. Không giảm token/crop size dựa vào suy đoán.
4. Chạy capture + detection + caption + search + playback cùng lúc; query khác nhau và query lặp; 15 phút nghiệm thu, 30 phút thử bền. Thêm mất mạng ngắn, stop ở biên segment, disk gần ngưỡng và backend restart.
5. Trên Chrome thật, đối chiếu timestamp/bbox/đúng người, camera indicator tắt khi dừng, trạng thái partial và kết quả không tự đổi. Diễn tập góc webcam và Wi-Fi lớp; không dùng cảnh một người làm bằng chứng đủ cho lớp đông.
6. Diễn tập chuyển chế độ trong cùng app: tắt live hoặc gây lỗi tác vụ/backend live, dừng đúng tác vụ rồi dùng upload đủ luồng. So checksum/schema kho upload trước/sau tác vụ live; chỉ cho phép thay đổi do chính lượt upload thử tạo ra. Kiểm tra JS state, bộ lọc, nguồn media và thời gian giải phóng tài nguyên; phân biệt lỗi live đã xử lý với crash toàn app hoặc lỗi Qwen/VPS/Mac dùng chung.

Runner chung: `.venv/bin/python -m pytest -q`. Test live mới dự kiến trong `tests/test_live_sessions.py`, `test_live_snapshot.py`, `test_live_media.py`, `test_live_scheduler.py`, `test_live_recovery.py`; bổ sung ca tắt live, lỗi live và chuyển nguồn trong cùng app. Sau mỗi lát cắt chạy nhóm liên quan rồi chạy regression upload ở điểm tích hợp. Regression retrieval fixture: `.venv/bin/python scripts/benchmark-hybrid.py retrieval --fixture --repeat 2` nếu thay core index/retrieval. Kiểm tra `git diff --check` và link tài liệu khi cập nhật docs.

Kết quả triển khai được cập nhật tại [báo cáo kiểm chứng](../../docs/live-camera-verification-20261209.md): kiểm thử tự động và Chrome dùng media giả lập; VPS có kiểm tra Qwen thật bằng ảnh vẽ tổng hợp. Chưa quay webcam vật lý hoặc gửi footage lớp. Sơ đồ được rà soát luồng và cú pháp bằng đọc tay, chưa render trực quan.

## 13. Rủi ro và điều kiện đổi phương án

| Rủi ro | Cách phát hiện và phản ứng |
| --- | --- |
| Người xa quá nhỏ, bị bàn/ghế che | Đối chiếu crop trước khi tăng throughput; thử 1080p/góc máy tốt hơn. Nếu vẫn không đọc được thì ghi giới hạn, không cam kết tìm đủ lớp. |
| Nhiều track mới khiến Qwen quá tải | Theo dõi admission, tuổi candidate, thời gian có caption đầu và skipped; fairness/ngân sách trước tăng concurrency, không chỉ tăng interval. |
| Query tranh GPU với caption | Đo tải kết hợp và p95; ưu tiên có giới hạn giữa request. Không hứa preempt một inference đang chạy. |
| Live gây hồi quy upload | Tách logic và lifecycle live trong cùng app; bắt lỗi, có thể tắt live, giữ dữ liệu/worker upload và thử LIVE-13/14/15. Kiểm tra cả UI lẫn API, không chỉ đổi nhãn nguồn. |
| Hai chế độ dùng chung ứng dụng/Qwen/VPS/Mac | Ngừng tải live trước khi dùng upload, kiểm tra dependency chung; không cam kết tiếp tục không gián đoạn nếu process toàn app hoặc hạ tầng chung ngừng hoạt động. |
| Recorder buffer hoặc sai timebase | P0/P2 kiểm tra segment khi đang thu và đồng hồ test; đổi capture adapter nếu browser không đáp ứng. |
| Cloud hoặc mạng lớp chậm | So video bitrate + crop bandwidth với uplink thực; spool có giới hạn, hiển thị lag, không xóa dữ liệu chưa gửi. |
| VPS đang dừng hoặc disk không đủ | Preflight trước triển khai/demo; cần chủ động bật đúng lúc khi được giao vận hành. Đề xuất mở rộng lưu trữ nếu cần, không provision trong kế hoạch. |
| Dùng boot disk làm kho duy nhất | Không xóa VM; ghi giới hạn autoDelete. Tách data disk nếu cần độc lập vòng đời VM; không coi là backup nếu vẫn cùng một bản dữ liệu. |
| Thay đổi chồng working tree hiện tại | Khi bắt đầu code, đối chiếu lại diff/base, tách nhánh/worktree phù hợp, không revert thay đổi đang làm. |

VPS có GPU hiện hữu giúp ưu tiên tái sử dụng, nhưng thời gian chạy VM, disk và network có thể phát sinh phí; không gọi phương án này là miễn phí. Không cần thêm dịch vụ cloud ở bản đầu nếu dung lượng và độ trễ VPS đạt. Nếu không đạt, đo và so phương án mở rộng cụ thể thay vì tự chuyển sang nhiều nhà cung cấp.

## 14. Bước tiếp theo khi bắt đầu triển khai

Lõi P1–P5 và các kiểm tra kỹ thuật đã được triển khai theo báo cáo kiểm chứng. Phần tiếp theo là thử camera vật lý tại góc quay dự kiến, P6/P7 với cảnh lớp hợp lệ: đo độ tươi, thời gian mỗi người nhìn rõ có caption, chất lượng crop và drift trong phiên 15 phút; điều chỉnh budget/độ phân giải theo số đo. Không suy ra đã đạt các mục tiêu này từ fixture hoặc một lượt smoke VPS.

## Nguồn kỹ thuật

- [Kiến trúc hiện tại](../../docs/architecture.md), [setup VPS](../../docs/setup.md#qwen-trên-vps-của-chủ-dự-án), [spec MVP](../../docs/specs/002-local-multi-camera-mvp.md), [spec retrieval](../../docs/specs/003-caption-and-hybrid-search.md), [workflow](../../docs/workflow.md).
- [MDN: MediaRecorder dataavailable](https://developer.mozilla.org/en-US/docs/Web/API/MediaRecorder/dataavailable_event): timeslice có thể trễ; stop phát phần dữ liệu cuối, cần quản lý đồng hồ riêng.
- [FFmpeg: segment muxer](https://ffmpeg.org/ffmpeg-formats.html#segment): biên segment phụ thuộc keyframe, cần kiểm tra PTS và khả năng seek.
- [Ollama FAQ](https://docs.ollama.com/faq): số request song song và queue cấu hình được, tăng song song tiêu tốn thêm bộ nhớ; phải đo trên dịch vụ thực tế.
