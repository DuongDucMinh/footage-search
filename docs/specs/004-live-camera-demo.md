# Spec 004 · Camera trực tiếp trong ứng dụng tra soát

Trạng thái: đã triển khai Kho video/tra cứu hai nguồn; [kiểm chứng offline](../live-library-revision-20261209.md) và [pilot video thật trên VPS ngày 10/12](../live-real-test-20261210.md) ghi bằng chứng cùng giới hạn. [Kế hoạch và acceptance chi tiết](../../.claude/plans/live-camera-cloud-demo.md). Môi trường nghiệm thu: Mac của chủ dự án, Chrome và VPS Google Cloud hiện có. Đây là demo một webcam, không phải cam kết vận hành camera production.

## 1. Hành vi người dùng

**Kho video** là nơi quản lý cả hai cách tạo video: **Nạp video có sẵn** và **Thu trực tiếp**. Preview, cấu hình camera và nút kết nối/dừng thu nằm trong phần thiết lập; xem và xóa phiên thực hiện trên thẻ video trong Kho video. Phiên đã dừng trở thành một mục bền vững trong kho, có nguồn gốc thu trực tiếp, camera, giờ ghi, trạng thái và thời lượng. Sau reload/restart, người dùng vẫn có thể chọn, xem và tra cứu lại; không yêu cầu tạo lại phiên hoặc nạp lại video cloud.

Mỗi thẻ có nút **Xóa** và yêu cầu xác nhận trước khi xóa video cùng dữ liệu tra cứu liên quan. Không xóa phiên đang thu hoặc đang hoàn tất; người dùng cần dừng và chờ phiên kết thúc. Không xóa clip đang xử lý; clip đang chờ có thể xóa. Các nhãn nguồn và trạng thái nằm cùng hàng khi đủ chỗ.

Kho có bộ lọc tất cả, video đã nạp hoặc video thu trực tiếp; mỗi thẻ ghi rõ nguồn, không khẳng định nơi lưu khi chưa có thông tin đáng tin cậy. Phiên hoàn tất chưa đầy đủ hiển thị trạng thái cùng mốc video đã lưu và mốc có thể tra cứu; trạng thái này không khẳng định video bị mất.

Hai mục thiết lập ban đầu được thu gọn; chọn một thao tác để mở mục tương ứng, chọn lại để thu gọn. Chuyển hoặc thu gọn thiết lập không dừng phiên đang thu. Bấm vào thẻ hoặc nút **Xem video** của clip đã sẵn sàng để mở cửa sổ phát toàn bộ clip; phiên live mở một video liền mạch của phần timeline đã lưu, có native seek theo mốc toàn phiên, không hiển thị lựa chọn từng chunk. Trong lúc đang thu, URL được pin theo prefix đã commit khi mở player. Khi chưa có đoạn hoặc không tải được, cửa sổ hiển thị trạng thái tương ứng.

**Tra cứu** có hai checkbox độc lập: **Video đã nạp** và **Video thu trực tiếp**. Mặc định cả hai được chọn; người dùng có thể chọn riêng một nguồn hoặc cả hai. Không cho gửi truy vấn khi bỏ chọn cả hai. Dùng cùng ô query, bộ lọc khu vực/camera/video/giờ ghi, danh sách xếp hạng và player. Người dùng tìm ngoại hình ngay trong lúc thu trên dữ liệu đã công bố; di chuyển từ Kho video sang Tra cứu không tự dừng camera. Có chỉ báo đang thu và đường quay về/nút dừng luôn dễ tìm. Kết quả không tự thay khi có dữ liệu mới.

Nếu camera hoặc backend live lỗi, thông báo nằm trong phần live; người dùng có thể dừng live và trở về upload trong cùng ứng dụng. Không yêu cầu app/cổng local/môi trường Python thứ hai. Không biến việc khởi động app upload thành phụ thuộc vào live backend đang khỏe.

Chỉ video và bằng chứng của phiên live mới lưu lâu dài trên cloud; không di chuyển kho upload cũ. Không thu âm. Không tự xóa phiên cloud; người dùng chọn xóa. Giữ bản tạm Mac tới khi nhận xác nhận lưu cloud và các tác vụ local đã dùng xong, có giới hạn dung lượng.

## 2. Ranh giới xử lý

- Trình duyệt sở hữu webcam, preview và stream nén. Chỉ lấy mẫu một số ảnh cho phân tích, không lưu từng frame của video thành ảnh.
- Mac nhận stream theo thứ tự, giữ header/init và dùng một FFmpeg demux/encode pipeline cho phiên để tạo segment video độc lập có thể phát ngay khi đã đóng. Không giả định từng blob MediaRecorder độc lập giải mã được.
- Detector/tracker local không chờ caption. Frame queue giữ hình mới nhất; ID track liên tục qua segment nhưng chỉ có ý nghĩa trong session/epoch.
- Candidate được mô tả bằng crop bbox; giao bbox không tự chặn caption hoặc search. Dữ liệu cũ thiếu metadata vẫn tra cứu được nhưng không thể khẳng định crop chỉ chứa người chính.
- Backend live VPS giữ DB, FTS/BM25, media và gọi Qwen qua loopback. Crop và ảnh toàn cảnh phải cùng frame và có bbox/timebase tương ứng.
- Admission caption theo ngân sách, có giới hạn số job, TTL, aging/công bằng giữa các track và thống kê bỏ mẫu. Không chuyển caption cũ thành bằng chứng ở mốc mới.
- Tái sử dụng semantics tra cứu, `unknown`, kết quả cùng mốc và ranking hiện tại. Không sửa mặc định xử lý file chỉ để phục vụ live.

## 3. Thời gian, công bố và truy vấn

Tất cả offset là số nguyên millisecond kể từ đầu media phiên, không tính từ lúc upload/caption xong. Media PTS và timestamp frame phải có ánh xạ được kiểm chứng; không tính thời gian bằng số blob hoặc số frame đã phân tích. `recorded_at` là ngày giờ có timezone; UI hiển thị giờ địa phương cùng offset khi cần.

Manifest video giữ sequence, start/end PTS thực tế, checksum và trạng thái commit; không giả định mọi đoạn dài đúng cấu hình. Mỗi đoạn cần độc lập phát/seek, hoặc hợp đồng init+fragment phải được player hỗ trợ rõ ràng.

Mốc `published_through_ms` chỉ tiến qua các cửa sổ đã đóng liên tiếp sau khi:

1. Các frame được lấy mẫu trong cửa sổ đã qua detector/tracker.
2. Các job caption được nhận có kết quả hoặc trạng thái kết thúc rõ lý do; cửa sổ không có người cũng có thể kết thúc.
3. Media tương ứng đã được cloud xác nhận lưu bền; caption/facts/index đã sẵn sàng.
4. Transaction publication ghi version và watermark nhất quán.

Mẫu bị bỏ, crop quá nhỏ/mờ hoặc model lỗi tạo thiếu phủ, không phải bằng chứng phủ định. Cửa sổ partial phải có số lượng/lý do; watermark không có nghĩa mọi người hoặc mọi frame đều được phân tích. Không lấy caption có offset lớn nhất làm watermark khi phía trước còn pending. Không backfill kết quả trễ vào version đã đóng.

Server chốt version và watermark của **mọi phiên live trong phạm vi đã chọn** trước parse/verification. Mọi quan sát, shortlist, cache và gallery dùng cùng snapshot; publication mới không lọt vào kết quả đang chạy. Truy vấn hợp nhất parse bộ điều kiện một lần, dùng cùng thứ tự/ý nghĩa điều kiện cho cả upload và live, sau đó hợp và xếp hạng theo quy tắc hiện tại. Không lấy caption hoặc embedding live ghi lâu dài vào kho local chỉ để tìm chung. Không giữ DB transaction chờ model/network.

Danh mục dùng khóa có namespace `upload:<clip_id>` và `live:<session_id>`. Bằng chứng giữ nguồn/track/run hoặc session đúng của nó; hai nguồn có cùng ID thô không được gộp. Đọc tên camera/khu vực/giờ trong câu truy vấn trên danh mục hợp nhất trước khi chia phạm vi sang hai kho. Bộ lọc của người dùng lấy giao với phạm vi trong câu. Không tự bỏ bộ lọc khi đi qua nhánh live.

## 4. API công khai của cùng ứng dụng

Các route live được mount dưới `/api/live`; upload `/api/clips` và media cũ giữ hợp đồng. `/api/search` mở rộng có tương thích ngược để tìm trên một hoặc hai nguồn; `/api/library` cung cấp danh mục hợp nhất. Backend cloud có route nội bộ phục vụ snapshot/criteria, segment/candidate/window; trình duyệt không tự khai track/observation có quyền công bố.

| Route đề xuất | Hợp đồng |
| --- | --- |
| `GET /api/library` | `{items,availability,warnings}`; item có `source_key`, `source_type`, metadata lọc, trạng thái và mốc/version live. Cache metadata cần cho kho; không cache caption/index/media cloud lâu dài trên Mac |
| `POST /api/search` | Thêm `source_types: ["upload","live"]` mặc định cả hai, `source_keys` tùy chọn. Một phần tử cho phép chọn riêng một nguồn; mảng rỗng/giá trị sai trả422. Giữ hỗ trợ các field bộ lọc hiện có |
| `GET /api/live/config` | Cho UI biết live có cấu hình/khả dụng và giới hạn; lỗi chỉ ảnh hưởng live |
| `GET /api/live/sessions` | Liệt kê phiên cloud đã lưu và trạng thái |
| `POST /api/live/sessions` | JSON area/camera/camera_name/recorded_at nếu có, video_mime_type, chunk_duration_ms; trả session_id, status, timebase, giới hạn và URL cần dùng |
| `PUT /api/live/sessions/{id}/chunks/{seq}` | Blob nén có thứ tự, checksum; ACK nhận bền tại spool local phải phân biệt ACK cloud segment; retry cùng ID không ghi stream hai lần |
| `POST /api/live/sessions/{id}/frames` | JPEG lấy mẫu, sequence và timestamp_ms; queue latest-frame giới hạn; detector local tự tạo track/crop |
| `GET /api/live/sessions/{id}` | Trạng thái, recorded/uploaded/contiguous/published offsets, version, coverage/skipped/error và số byte tạm |
| `POST /api/live/sessions/{id}/search` | Query và tùy chọn tương thích hiện tại, response có as_of_version/as_of_ms, results/coverage; không tin client tự nới cutoff |
| `GET /api/live/sessions/{id}/evidence/{evidence_id}` | Ảnh/crop, observation thuộc snapshot, bbox/track, URL video và seek_ms/segment_start_ms |
| `GET /api/live/sessions/{id}/timeline` | Danh sách đoạn đã lưu để xem lại toàn phiên, gồm đoạn không có observation |
| `POST /api/live/sessions/{id}/stop` | Mốc cuối và chế độ hoàn tất; idempotent, chờ hữu hạn, partial nếu không thể hoàn tất |
| `DELETE /api/live/sessions/{id}` | Xóa chủ động đúng phiên, xử lý các tác vụ đang ghi trước, có thể retry |

Tên field chi tiết do SE và UI thống nhất khi tích hợp, phải giữ các ý nghĩa trên và có test payload. Không hardcode fake caption hoặc observation trong đường thật. Có thể inject fake model/detector chỉ ở fixture.

Response tìm kiếm hợp nhất giữ conditions, results và coverage tương thích, thêm source type/key của từng thẻ và availability/snapshot theo nguồn. Khi live backend không truy cập được, truy vấn cả hai vẫn trả kết quả upload với cảnh báo rõ phần live chưa được tra cứu. Truy vấn chỉ live báo không khả dụng; không đổi lỗi kết nối thành “không tìm thấy”. Nếu model Qwen dùng chung không truy cập được thì báo lỗi model riêng, không hứa upload vẫn tìm được khi dependency chung hỏng.

Kho phải giữ được metadata phiên thu đã biết sau restart hoặc mất backend để không làm video biến mất; khi cloud không truy cập được ghi trạng thái chưa kết nối và khả năng xem/tìm bị giới hạn. Khi kết nối lại, đối chiếu danh mục thật và xóa mục đã được người dùng xóa, không hồi sinh từ cache cũ.

## 5. Media, dừng và lỗi

Ảnh toàn cảnh/crop được lưu trước khi evidence xuất hiện. Video trả cho player gồm đoạn đã đóng quanh evidence, hoặc danh sách đoạn với ánh xạ toàn phiên → offset phát. Gần mốc sẵn sàng, phần sau evidence có thể ngắn hơn; không đợi tương lai để mở video. Giữ khả năng xem các đoạn khác trong phiên dù không có kết quả tìm kiếm.

Stop phía trình duyệt dừng camera ngay và gửi blob cuối. Stop thông thường flush media rồi kết thúc các job đã admitted theo deadline, không dựng lại backlog của mọi candidate bị bỏ. Khi live không tốt và người dùng chủ động dừng để dùng upload, ngừng admission/retry live, giải phóng detector và giữ phần chưa ACK để hoàn tất sau; không chặn upload vì đợi toàn bộ backlog. Việc chỉ đổi tab hoặc checkbox phạm vi tìm kiếm không có ý nghĩa dừng thu.

Upload media idempotent theo ID/checksum. Cloud ACK chỉ sau kiểm tra, flush/atomic rename và commit metadata. Mac không xóa spool chưa ACK cloud. Khi spool/disk gần đầy thì dừng thu có thông báo và bảo toàn dữ liệu chưa gửi, không tự xóa phiên cũ. Recovery không công bố evidence có media thiếu/hỏng, không nhân đôi observation/FTS.

Lỗi tác vụ live phải được giữ trong lifecycle live, không làm thoát app hoặc dừng worker upload. Nếu process toàn app crash hoặc VPS/Ollama/Mac dùng chung hỏng thì không cam kết upload vẫn hoạt động ngay; thông báo đúng dependency bị lỗi. Không tự restart model, VM hoặc dịch vụ người khác đang dùng để phục hồi live.

## 5a. Quyền vận hành và dọn dữ liệu sau thử nghiệm

Người dùng ban đầu yêu cầu dừng toàn bộ và tự khởi động; ngày 10/12 cho phép bật lại VPS để kiểm thử luồng/video thật, với điều kiện tắt khi hoàn tất. Quyền này áp dụng cho lượt kiểm thử được ghi trong báo cáo, không tạo cơ chế tự bật VM trong ứng dụng. Người dùng sau đó yêu cầu hai lệnh bật/tắt toàn bộ demo. Launcher chỉ chạy khi người dùng gọi `scripts/demo.sh start|stop`; app không tự bật VM. Sau bàn giao, người dùng chủ động khởi động theo setup; preflight phải phân biệt thiếu cấu hình, timeout/tunnel, backend cloud và model. Không coi health check thành công trước đó là bằng chứng dịch vụ vẫn sẵn sàng sau nhiều phút hoặc khi SSH ngắt.

Chỉ xóa video thử do agent tạo theo ID/nhãn đã xác minh, gồm cả các phiên MOT17 trong kho thử riêng của lượt được cho phép ngày 10/12. Không xóa mọi phiên live vì có phiên người dùng đã quay. Phiên TRO-1 (`dbc857aefa2b44a9a161d688c1dfbfcb`) và spool chưa ACK được giữ lại; phiên đã được đánh dấu stopped_partial khi dừng toàn bộ.

## 6. Nghiệm thu và phép đo

[Kế hoạch](../../.claude/plans/live-camera-cloud-demo.md#11-tiêu-chí-nghiệm-thu) giữ mô tả LIVE-01 đến LIVE-24. Các nhóm bắt buộc:

| ID | Nhóm hành vi |
| --- | --- |
| LIVE-01/13/14/15 | Một app hai chế độ; live tắt/lỗi không làm hồi quy upload; đổi nguồn không giữ nhầm kết quả/media |
| LIVE-02/05 | Lưu toàn phiên, timebase/PTS/bbox đúng kể cả bỏ frame, video mở được trong lúc thu và qua biên đoạn |
| LIVE-03/04 | Watermark liên tiếp, trạng thái partial và snapshot truy vấn đúng |
| LIVE-06/07/08/12 | Stop/retry/ACK/recovery/disk và xóa đúng phiên |
| LIVE-09/10 | Queue giới hạn, công bằng, track scope và bằng chứng cùng mốc/unknown |
| LIVE-11 | Đo độ trễ công bố/query cùng chất lượng và độ phủ cảnh đông |
| LIVE-16/17 | Kho quản lý cả nạp/thu, phiên bền sau restart; chọn một trong hai nguồn hoặc cả hai |
| LIVE-18/19 | Cùng criteria/ranking/snapshot, khóa nguồn không xung đột, bộ lọc hợp nhất |
| LIVE-20/21 | Thiếu nguồn phải báo coverage đúng; chẩn đoán/vận hành không tự bật VPS, dọn đúng dữ liệu thử |
| LIVE-22 | Lệnh start chủ động bật VM/backend/tunnel/app, preflight và log; start lặp không nhân tiến trình, lỗi khởi động rollback đúng tài nguyên vừa tạo |
| LIVE-23 | Lệnh stop yêu cầu browser dừng/flush, chờ upload và media ACK trước teardown; token/identity ngăn tắt nhầm process; timeout giữ dịch vụ để retry |
| LIVE-24 | Partner chạy local trên Windows/macOS/Linux, upload không phụ thuộc VPS; backend live tùy chọn cùng máy, hướng dẫn và fixture đủ dependency |

Mục tiêu hiệu năng đề xuất từ plan: p95 lag ready ≤15 giây sau warm-up, p95 query ≤10 giây trong phiên 15 phút ổn định, không tăng backlog mãi. Phải đo cả tỷ lệ bỏ mẫu và thời gian track lần đầu có caption, không coi latency của số ít job thành công là đã bao phủ lớp 60 người. Chất lượng người hàng xa và góc quay được thử riêng. Các mục tiêu này chưa được đo hoặc chứng minh bằng test giả lập.

Kiểm thử hồi quy tự động dùng media giả lập và fake model. Pilot được người dùng cho phép có thể dùng video công khai với detector/model thật trên kho riêng; không tự quay webcam hoặc gửi footage lớp. Đánh dấu riêng phần chỉ được fixture chứng minh, phần đã qua Chrome synthetic stream, phần đã qua VPS và phần chưa có điều kiện thử trong lớp.

## 7. Launcher Mac theo lệnh người dùng

`scripts/demo.sh start|stop|status` điều phối các dịch vụ đã mô tả; không thay kho dữ liệu hay tự đồng bộ source lên VPS. Cấu hình mặc định dùng VM hiện tại, kho upload `data/local`, spool `data/live-demo`, cloud `~/footage-live/runtime`. Log và state điều khiển nằm trong `data/demo-control`, ngoài Git. Token điều khiển một lần chạy chỉ nằm trong state có quyền hạn chế và environment, không in vào log/command line.

App chỉ mở API điều khiển khi có `FOOTAGE_DEMO_ID` và `FOOTAGE_DEMO_TOKEN` trong profile local. `GET /api/demo/status` và `POST /api/demo/prepare-stop` cần Bearer token đúng. Prepare-stop đặt cờ cho poll status của camera để browser dùng luồng stop sẵn có: tắt track, gửi blob cuối, đợi ACK rồi finalize. Khi đang drain, không nhận ingest mới; ingest đã bắt đầu truyền body trước đó được theo dõi từ ASGI ingress và hoàn tất. Status chưa ready nếu có request ingest, phiên live đang chạy/chưa ACK hoặc upload queued/running. Spool lịch sử từ process trước được giữ nguyên, không tự replay hoặc coi thành camera đang thu.

Stop có thời hạn chờ; chưa ready thì báo lỗi, giữ app/tunnel/VM và state để retry. Khi ready, dừng đúng tiến trình của run đã xác minh và tắt VM đã ghi trong state, kể cả VM đã RUNNING trước lệnh start: đây là ý nghĩa người dùng yêu cầu **tắt toàn bộ**. Ngược lại, rollback do start lỗi chỉ thu hồi tài nguyên vừa tạo, không tắt VM đã chạy từ trước. Khi không có state, stop không tự đoán process/VM để tắt. Không xóa media/DB/spool khi stop.

[Bằng chứng launcher LIVE-22/23](../demo-launcher-verification-20261210.md): fixture/API/Chrome và vòng GCP thật được phân biệt rõ; không suy ra nghiệm thu lớp 60 người từ lifecycle.

## 8. Partner chạy cùng ứng dụng hoàn toàn local (LIVE-24)

Upload/tra cứu giữ cách chạy Ollama localhost 11434, không bắt buộc launcher Mac hoặc `LIVE_BACKEND_URL`. Partner muốn camera có thể chạy backend profile `cloud` ngay trên máy mình ở 127.0.0.1:8771, app profile `local` ở 8765; video/DB live nằm local và dùng cùng snapshot/evidence API. Windows PowerShell và macOS/Linux có [hướng dẫn riêng](../partner-local-setup.md). Không giả định tốc độ bằng VPS hoặc cấu hình hardware giống chủ dự án.

LIVE-24 nghiệm thu source/fixture: upload khi live unset vẫn nhận file; hai profile cùng host, roots tách, ACK/stop/persistence/search hợp lệ; package app không nhập Unix launcher; CI Windows không lỗi collection từ test chỉ dành cho Mac; khai báo đủ dependency cho fixture live. [Bằng chứng và giới hạn native](../partner-local-verification-20261210.md).

## 9. Video liên tục và trạng thái thân trên (LIVE-25/26)

LIVE-25: player Kho và evidence live dùng một URL MP4 Range-capable với cutoff toàn phiên. Seek xuyên biên segment không đổi nguồn/nút chunk; prefix có gap/missing file báo lỗi. Snapshot cũ bất biến khi video mới đến; cache dẫn xuất có quota/TTL và bảo vệ response đang truyền, không xóa segment gốc. Proxy không đọc toàn video vào RAM local.

LIVE-26: truy vấn “người không mặc áo” giữ đúng ý định shirtless. Chỉ explicit bare-body trong caption/fact tạo match; phụ kiện, dữ liệu omitted hoặc “no visible clothing” không tự suy thành không mặc áo. Áo nhìn thấy cho mismatch; mâu thuẫn cho unknown. Facts legacy được đọc lại an toàn từ caption explicit; BM25/exhaustive và hai nguồn cùng giữ semantics/time/snapshot. [Bằng chứng TRO-2 và kiểm thử](../live-playback-tro2-fix-20261211.md).

LIVE-27: identity live là `(session, pipeline generation, raw tracker ID)`; khoảng cách wall-clock giữa hai frame không tạo identity mới. `TRACK_GAP_MS` chỉ phục vụ khoảng hiển thị bằng chứng, không dùng để tách người do detector chậm/drop frame. ID cũ đúng dạng `(session, raw ID, first timestamp)` được gom search-only theo session/raw ID vì phiên cũ không có cơ chế resume pipeline; không gộp raw ID khác hoặc generation khác. Một thẻ chọn một observation tốt nhất, không cộng thuộc tính giữa các observation.

LIVE-28: khi caption cũ bỏ sót rõ thân trên, cho phép review ảnh có chủ đích, dùng toàn cảnh có bbox mục tiêu và crop, lưu hash ảnh/model/prompt cùng kết luận có version. Caption/facts/track gốc không bị sửa. Review chỉ xuất hiện trong snapshot từ version công bố review trở đi; `unknown` không tạo fact vắng áo. Không tự chuyển “no visible garments” thành shirtless. [Điều tra TRO-1 và track](../live-shirtless-tracks-fix-20261211.md).

## Bổ sung cho kho, trình phát và độ trễ

- **LIVE-02/05**. Thẻ phiên có đoạn 0 đã công bố tải một ảnh đại diện khi cuộn đến và dùng lại khi danh mục làm mới. Lỗi giải mã vẫn cho phép xem video. Không mượn ảnh từ phiên khác hoặc tải toàn phiên chỉ để lấy ảnh.
- **LIVE-05/27**. Với quỹ đạo đã ghim, kiểm tra nguồn, thế hệ, phiên bản và liên kết bằng chứng. Khi thiếu quỹ đạo, chỉ đánh khung tại mốc có đúng session, evidence ID, thời gian và bbox hợp lệ. Hiện thông báo giới hạn, không dùng bbox lân cận hay tự nối qua khoảng mất dấu. Toàn phiên và đoạn ngắn cùng dùng mốc tuyệt đối trên giao diện, chỉ trừ thời điểm bắt đầu đoạn khi điều khiển video.
- **LIVE-09/10**. Giữ riêng dữ liệu detector và ảnh gửi tạo mô tả. Trong cùng lượt ưu tiên và tuổi track, ưu tiên vùng ít chồng người. Ngoài ảnh ít nhất 48 × 48 px, nhận thêm ảnh đứng rộng từ 32 px và cao từ 96 px. Hạn mức chọn ảnh giữ nguyên. Đây là ngưỡng thử nghiệm.
- **LIVE-10/11**. Với truy vấn một màu và một loại áo/quần rõ nghĩa, dành ngân sách xác minh cho mô tả có thể khớp. Khi đã đủ điểm trên một track, chỉ bỏ qua ứng viên không thể cải thiện thứ hạng trên cùng run và track. Không cộng bằng chứng khác thời điểm. Mô tả áo trắng hoặc đen lặp từ ba lần và đối lập mạnh với độ sáng vùng giữa ảnh được coi là chưa xác minh. Với câu chỉ tìm áo trắng, nếu người chiếm dưới 10% diện tích khung hình và có rủi ro chồng người, tạm bỏ ứng viên khi màu trắng tập trung ngoài vùng thân trên. Vẫn giữ kết luận đã duyệt. Kiểm tra điểm ảnh không được tự tạo kết quả khớp. Thời gian chờ camera và số lượt gọi model phải được phân biệt với thời gian xử lý video đã nạp.
- **LIVE-11**. Mỗi lần gọi model phục vụ tìm live nhường lượt cho hàng đợi sau khi hoàn thành. Giới hạn 96 token cho mô tả ảnh dạng văn bản tự do và 128 token cho kết luận xác nhận mục tiêu dạng JSON. JSON thiếu trường hoặc bị cắt không được tính là bằng chứng. Không dùng lại kết quả tìm khi phiên bản nguồn thay đổi.
- **LIVE-11**. Proxy tìm từng phiên và API tìm hợp nhất dùng chung `LIVE_SEARCH_TIMEOUT_SECONDS` cho cả lượt tìm trên một phiên. Giữ timeout riêng cho thao tác đọc trạng thái và dữ liệu tracking.

- **LIVE-03/16/18**. Khi chuyển từ Kho video sang Tra cứu trong cùng tab đang thu, đưa phần tử xem trước của camera sang ô nhỏ bên cạnh bộ chọn nguồn. Dùng cùng MediaStream và mốc video. Ô cho biết mã camera, mốc đã công bố hoặc đang chờ dữ liệu đầu tiên, và có nút chọn riêng phiên. Truy vấn ghim mốc đã công bố khi gửi. Nếu phiên đang thu chưa có bằng chứng, hiển thị trạng thái đang chờ và cho phép tìm lại trong khi camera tiếp tục thu.
