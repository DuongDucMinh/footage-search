# UX bàn giao: Kho video và tra cứu hợp nhất

## Hành trình

**Kho video** có hai hành động chính: **Nạp video có sẵn** và **Thu trực tiếp**. Form upload cũ giữ nguyên. Panel live trong Kho chứa metadata khu vực/camera, preview, kết nối, dừng, trạng thái đã ghi/đã sẵn sàng, retry chunk, chọn phiên, xem timeline và xóa phiên có xác nhận. Danh mục dùng một thẻ cho mỗi upload hoặc phiên live đã lưu; thẻ live thể hiện nguồn, trạng thái, thời lượng, camera và nút **Tra cứu**.

Khi bấm Tra cứu từ một thẻ, Search mở với đúng loại nguồn và video/phiên đó được chọn trong bộ lọc. Trên Search, hai checkbox **Video đã nạp** và **Camera trực tiếp** độc lập, mặc định cùng bật. Bỏ cả hai bị ngăn; có thể chọn upload, live hoặc cả hai. Query, khu vực, camera, video/phiên và khoảng giờ áp dụng cho danh mục hợp nhất. Kết quả được xếp chung, ghi rõ nguồn trên từng thẻ và dùng player/evidence chung.

Điều hướng từ Kho sang Tra cứu không dừng capture. Search hiện chỉ báo đang thu và liên kết về Kho; người dùng quay lại panel để dừng. Query trong lúc thu chốt snapshot phía server tại thời điểm nhận; không tự refresh kết quả khi watermark/version tiến lên. Kết quả có thể giữ lại nếu một nguồn thiếu coverage, kèm cảnh báo nguồn nào chưa được tra.

## Hợp đồng frontend

- `GET /api/library` trả `{items,availability,warnings}`. Mỗi item có `source_key` (`upload:<clip_id>` hoặc `live:<session_id>`), `source_type`, area/camera/name/label/recorded_at/status/origin/live_state và thời lượng/watermark/version nếu là live. `availability.live` có `configured`, `available`, `error`, `error_code`.
- Search gửi `POST /api/search` với `source_types: ["upload","live"]` (bỏ thuộc tính là cả hai), `source_keys` tùy chọn gồm key có namespace, các filter cũ và query. `clip_id` cũ vẫn chỉ lọc upload. Không gửi nếu không có source type.
- Response giữ results/coverage tương thích, thêm `source_key`, `source_type`, `source_coverage`, `incomplete_sources`, `warnings`, `unknown` và `as_of_versions` keyed theo source_key. Với live, version và `as_of_ms` là snapshot server nhận tại thời điểm nhận truy vấn, không lấy mốc client làm thẩm quyền.
- Kết quả live giữ `session_id`, `evidence_url`, `scene_url`, `thumbnail_url`, `media_url`, `segment:{url,start_ms,end_ms,seek_ms}`. Evidence endpoint trả scene/crop, segment URL và seek. Video cần chờ metadata/seeked rồi mới báo đã mở đúng mốc.
- Capture tiếp tục dùng hợp đồng đã thống nhất: `POST /api/live/sessions` gửi `recorded_at` từ đồng hồ máy với timezone rõ ràng ngay trước lúc tạo phiên/khởi chạy recorder; đây là wall-clock anchor của phiên, còn offset/PTS vẫn theo timebase media. Phiên cũ không có mốc này vẫn để thời gian ghi chưa biết, không tự suy diễn. UI `PUT` raw MediaRecorder chunk qua `chunk_url`; `POST` sampled JPEG qua `frame_url` với sequence/timestamp; `GET /api/live/sessions/{id}`; `POST .../stop`; `GET .../timeline`; `DELETE .../{id}`. UI không gửi track/bbox/observation.
- Nếu local live proxy/cloud không khả dụng, hiển thị hành động kiểm tra kết nối/cấu hình proxy và vẫn cho dùng upload nếu endpoint đó còn khả dụng. Không diễn đạt lỗi nguồn thành “không tìm thấy”. Với quota ACK `stop_capture`, dừng camera, giữ nguyên queue chưa ACK và trình bày lỗi dung lượng.

## Trạng thái và thao tác

| Trigger | Hiển thị | Hành động |
|---|---|---|
| Chưa kết nối camera | Preview chưa có, trạng thái sẵn sàng | Nhập khu vực/mã camera, cấp quyền, kết nối |
| Đang thu | Thời gian đã ghi và mốc live sẵn sàng; Search có liên kết về Kho | Tra cứu snapshot; tiếp tục capture qua điều hướng; quay về Kho để dừng |
| Đang hoàn tất / chunk chờ | Nêu rõ chunk còn giữ và trạng thái finalize | Thử gửi lại hoặc chờ hoàn tất; không xóa âm thầm |
| Phiên dừng | Thẻ còn trong kho, trạng thái/thời lượng/camera | Tra cứu, mở timeline, xóa sau xác nhận |
| Nguồn live chưa khả dụng | Cảnh báo actionable, không che kết quả upload | Kiểm tra mạng và local live proxy; tiếp tục với upload |
| Search đang chạy | Giữ query, nguồn, bộ lọc; response cũ không được áp dụng sau khi đổi checkbox | Đợi hoặc sửa phạm vi rồi gửi lại |
| Kết quả không có match | Nêu phạm vi coverage đã phân tích | Giữ nguồn thiếu/partial phân biệt với không match đủ coverage |
| Evidence video lỗi | Giữ card, query và ảnh evidence | Thử tải lại; đóng dialog trả focus về đúng card |

## Bàn phím và responsive

Checkbox nguồn là native controls; dùng Tab/Space, và trạng thái có thể chọn đồng thời. Nút camera, upload, Tra cứu, timeline và delete là native buttons; polling không lấy focus. Panel live nằm ở Kho, thao tác tìm không yêu cầu chuyển tab. `Tra cứu` từ thẻ đặt đúng namespace vào filter. Evidence dialog trả focus về card; timeline dialog trả focus về nút đã mở. Status dùng `role=status`, lỗi dùng `role=alert`; nguồn trên card có chữ, không chỉ màu.

Ở viewport hẹp, hai nút đầu Kho xếp hàng có thể xuống dòng; controls live thành hai cột; preview co theo container; thẻ video giữ metadata và hành động trong thứ tự đọc. Bộ lọc không ẩn khi chọn một loại nguồn.

## Bằng chứng kiểm thử

### UI hợp nhất, fake API và fake camera

Đã chạy Chrome headless ở viewport 390×844, `--use-fake-ui-for-media-stream` và `--use-fake-device-for-media-stream`. UI phục vụ từ temporary static fixture server; API đều được giả lập trong RAM, không khởi động app/backend/VPS, không bật camera vật lý và không gửi footage cá nhân. Fixture/script và server đã được đóng/xóa sau lượt chạy.

1. Hai checkbox mặc định cùng bật; request gửi `source_types: ["upload","live"]`. Chọn riêng upload gửi `["upload"]`. Bỏ cả hai làm nút Tra cứu disabled, báo chọn ít nhất một nguồn và không gửi request.
2. Trong lúc request giả lập đang chờ, đổi checkbox nguồn rồi mới trả response cũ: response stale không thay card đang hiển thị. Khi lọc upload-only, dropdown video/phiên không còn mục live.
3. Fake stream bắt đầu trong Kho video. Sau khi chuyển sang Tra cứu, track vẫn ở trạng thái `live`; số chunk fixture tăng 1→2 và số frame 10→22. Người dùng quay lại Kho và dừng thu.
4. Reload sau khi dừng vẫn render thẻ live từ `GET /api/library`. Từ trạng thái upload-only, bấm `Tra cứu` trên thẻ live chọn `source_types: ["live"]`, `source_keys: ["live:synthetic-04"]` và đúng option `live:synthetic-04`.
5. Response fixture với `as_of_versions: {"live:synthetic-04": 1}` và coverage cutoff 5000 ms được hiển thị `v1 đến 00:05`. Không có page error hoặc tràn ngang ở viewport 390 px.

### Kiểm chứng đã có trước thay đổi bố cục

Fake Chrome stream trước đó đã xác nhận camera 1280×720/15fps, frame/chunk requests 2xx, snapshot trong phiên, timeline và evidence player `currentTime=1.0s` cho mốc 00:01. Hai quota mock fixtures xác nhận ACK có `stop_capture` dừng thu và HTTP507 giữ chunk chưa ACK. Những lượt cũ này kiểm chứng capture/player/quota trước khi đưa panel sang Kho và chưa phải kiểm thử lại backend thật cho giao diện hợp nhất.

Chưa kiểm thử permission-denied, lỗi ổ cứng/quota trong UI mới, retry queue khi mạng ngắt, xóa session, screen-reader, phóng đại 200%, viewport thấp hơn hoặc tích hợp live-search thật qua backend ở bố cục mới. Camera thật, detector accuracy và lưu trữ VPS không thuộc lượt fixture này.
