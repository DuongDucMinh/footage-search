# Kiểm thử luồng thật · 10/12/2026

Người dùng cho phép bật lại VPS để kiểm tra video thật, sau đó phải dừng dịch vụ/VM. Báo cáo này bổ sung cho [lượt điều chỉnh giao diện](live-library-revision-20261209.md), không thay các giới hạn demo trong [spec 004](specs/004-live-camera-demo.md).

## Môi trường và phạm vi

Mac chạy ứng dụng local, YOLO/tracking qua MPS; Chrome headless dùng tệp làm nguồn camera qua MediaRecorder thật. Nguồn là `demo-videos/MOT17-07-street-00-10.mp4` (SHA256 `68fb42b40f4bf1543fc0f987ec82691378ceea2139a7e33c5746b63d04b8e6da`), xuất thành camera 1280×720, 15 FPS và lặp lại. [Ghi công và giấy phép](../archive/demo-legacy/SOURCES.md#mot17). Không quay webcam vật lý hoặc footage lớp học.

VPS `footage-ollama`, NVIDIA L4, Ollama/Qwen và backend cloud thật; source backend mới đã đồng bộ. Không mock detector, caption, query, DB, media hoặc network trong lượt này. Dùng kho upload/spool tạm riêng trên Mac và `~/footage-live/realtest-runtime-20261209` trên VPS. Không dùng DB/media `~/footage-live/runtime` hay xử lý lại TRO-1 của người dùng.

## Kết quả trước khi sửa lỗi phát hiện từ video thật

- Upload video 10 giây qua UI: ready sau **78,533 giây**; 72 observations, tracking 2,15 giây, VLM 74,49 giây, không lỗi định dạng caption.
- Thu live **65,799 giây**, lưu 33 segment liên tục từ 0 đến 65.799 ms; không lỗi detector, không bỏ frame do queue latest-frame, không lỗi JavaScript hoặc HTTP trong lượt thao tác.
- Trong lúc thu, tìm riêng live trả snapshot v1 đến 5.000 ms; tìm cả hai sau đó trả 3 thẻ từ upload và live tại snapshot v2 đến 10.000 ms. Lượt đầu chưa thấy người áo đen trong snapshot không chứng minh recall.
- Dừng hoàn tất sau **5,61 giây**, trạng thái `stopped_partial` do phân tích lấy mẫu/bỏ candidate. 75 caption hoàn tất, 17 sự kiện skip của cửa sổ, 0 pending; watermark cuối 65.799 ms, spool local 0 byte. Watermark không có nghĩa đã phân tích mọi người/mọi frame.
- Reload trang: phiên vẫn nằm trong Kho; tìm cả hai sau dừng trả 9 thẻ từ hai nguồn, 0,895 giây. Bốn truy vấn UI của lượt này mất 0,388–1,945 giây, không đủ mẫu để công bố p95.
- Backend cloud được dừng có chủ đích trong khi Ollama vẫn chạy: upload-only trả 200/2 thẻ; both trả 200/2 thẻ upload và cảnh báo `Live backend transport failed.`; live-only trả 503, không giả kết quả rỗng thành đã tìm xong.
- Khởi động lại backend từ cùng DB: giữ trạng thái, 33 segment và 7 thẻ live cho truy vấn áo đen. Chrome phát/seek được segment đầu, giữa và cuối (0/4/32), không lỗi decode. Proxy Range trả 206 với đúng 128 byte yêu cầu.

Lỗi phát hiện: FFmpeg suy diễn stream MediaRecorder thành **1.000 FPS**, lặp khung khi mã hóa mặc định CFR. Segment 2 giây có 2.000 frame, khoảng 8,7 MB; toàn phiên xấp xỉ 286 MB. Đây là lỗi lưu trữ và CPU có bằng chứng decode thực, không phải chi phí bắt buộc của camera 720p/15 FPS. Agent kỹ thuật sửa riêng đường live và bổ sung regression mô phỏng timebase của MediaRecorder. Lượt thử VFR đầu tiên đã loại được FPS phình nhưng xuất hiện khoảng hở PTS giữa segment (0–1.937 ms, đoạn kế bắt đầu 2.002 ms); cloud từ chối bằng lỗi `segment timeline gap`, watermark giữ 1.937 ms. Đã dừng và xóa phiên thử lỗi, không công bố qua đoạn thiếu. Lượt cuối bên dưới kiểm tra lại timeline trên Chrome thực sau khi chuyển sang CFR15. Một lỗi thống kê `admitted` đếm cả lúc nhận candidate và lúc hoàn tất cũng được kiểm tra riêng; không dùng số 167 cũ làm số crop đã nhận.

## Lượt kiểm tra sau sửa

Bản cuối dùng **CFR 15 FPS/timebase 1/15** theo PTS đầu vào, không sửa mốc CSV sau khi segment đã được ACK. Nguồn trên 15 FPS có thể giảm frame video lưu; frame phân tích vẫn dùng timestamp PTS. Encoder CRF26/maxrate 5 Mbps/buffer 10 Mbps, không upscale và giới hạn 1280×720. Fixture mô phỏng WebM `1k fps / 1k tbn` kiểm tra CSV liên tục, giải mã 30 frame/2 giây, kích thước nguồn, dung lượng và thời lượng thật.

Phiên cuối `16e9cf346ed94298929b60fea7d4a92b` bắt đầu 00:12:30 ngày 10/12 giờ Việt Nam. Đây là lượt riêng, không cộng thời gian upload/lượt lỗi trước đó.

| Phép đo | Kết quả |
| --- | --- |
| Thu/lưu toàn phiên | 181,733 giây; 91 segment 0–90, liên tục từ 0 đến 181.733 ms |
| Dung lượng chỉ video | 85.094.616 byte, khoảng 28,1 MB/phút; chưa gồm ảnh/caption/DB |
| Decode segment thật | 1280×720, 15 FPS, 30 frame/2 giây, 886.806 byte; trước sửa khoảng 8,9 MB/2.000 frame |
| Công bố cuối | v37, watermark 181.733 ms, ACK 91/91, spool 0 byte |
| Phân tích | 252 lượt admitted, 220 caption hoàn tất, 32 sự kiện skip, 0 pending |
| Dừng/flush | 4,001 giây; `stopped_partial`, phân tích lấy mẫu có thiếu phủ |
| Lỗi trong lượt chạy | Không lỗi JavaScript/HTTP/detector; 4 frame bỏ do queue latest-frame lúc đầu |
| Query UI | Upload-only: 0,280 s/2 thẻ; live-only khi thu: 0,877 s/1 thẻ; both khi thu: 0,804 s/3 thẻ; both sau dừng: 0,928 s/21 thẻ |
| Ready lag lấy mẫu sau 30 s | 30 mốc đo; trung vị 12,031 s; p95 mẫu 14,855 s; cao nhất 16,553 s |

Query live-only được giới hạn vào chính phiên mới; lượt both trả cả hai nguồn, chốt snapshot trước tìm. Query sau dừng giữ v37/as_of 181.733 ms, coverage partial/unknown. Các số skip/deferred/skipped local là bộ đếm sự kiện/detection, không phải số người duy nhất; chưa đủ breakdown để quy 32 skip cho lỗi caption. Các số latency từ ít lượt query và 30 mốc lấy mẫu không phải chứng nhận SLO 15 phút.

Root chạy full suite trên source cuối: **147 passed in 6,18 s**; `node --check footage_search/static/app.js` và `git diff --check` đạt. QA đối chiếu độc lập artifact cuối: đúng session, 91 segment liên tục, ACK, watermark, spool, Range 206/128 byte và cả hai nguồn. Working tree chưa commit trên HEAD `79bf514`, giữ các thay đổi retrieval/benchmark có từ trước. Hash 23 file trong package `footage_search` (đường dẫn tương đối, byte NUL, nội dung, byte NUL; loại cache Python): `be02047ef7fb47311751f1fc54093c76890194f9fb16bbee50e8e58575e553ad`.

## Khôi phục, dọn dữ liệu và trạng thái bàn giao

Sau lượt cuối, restart **cả app Mac và backend VPS** từ cùng kho thử: danh mục giữ phiên, tìm cả hai nguồn trả 21 thẻ, timeline vẫn 91 segment. Chrome phát/seek segment 0/4/90, đoạn cuối dài 1,733333 giây, không lỗi decode. Source trên VPS có cùng hash 23 file nêu trên.

Đã xóa chính xác 3 phiên MOT17 do lượt này tạo: `1448d12e40814077b539bc91b6dbbb0e`, `38b995ee4df34ed1bc21cccb71b5ddf3`, `16e9cf346ed94298929b60fea7d4a92b`. API DELETE trả 204; DB thử cuối không còn phiên trước khi xóa hai thư mục `realtest-*`. Đã dọn Y4M khoảng 207 MB, kho upload thử, segment/ảnh/crop/video tải về và spool tạm trên Mac. Bản video MOT17 nguồn trong `demo-videos` được giữ.

Kiểm tra read-only DB thật xác nhận TRO-1 vẫn `stopped_partial`; `~/footage-live/runtime` và spool local của phiên `dbc857aefa2b44a9a161d688c1dfbfcb` còn nguyên. Không sửa counter lịch sử của phiên cũ; bản sửa admitted áp dụng cho lần nhận/xử lý mới.

App, backend thử và tunnel đã dừng; các cổng 8765/8771/11435/18771 không lắng nghe. Doctor báo đúng cổng chưa mở và exit 1. Lệnh dừng hoàn tất; kiểm tra độc lập GCP trả **TERMINATED**. Không còn tiến trình app/tunnel/camera thử.

## Giới hạn thực tế

Đạt pilot tích hợp ngắn trên video thật với camera giả lập bằng tệp, model/DB/network thật. Chưa thử webcam vật lý, Wi-Fi lớp, lớp 60 người, góc/hàng xa hoặc phiên 15–30 phút. Chưa đo precision/recall: chỉ thử truy vấn áo đen và kiểm tra thủ công một crop áo đen. Retention cloud vẫn đến khi người dùng chủ động xóa; phiên thử bị xóa vì người dùng đã yêu cầu dọn dữ liệu do agent tạo. Raw chưa ACK của người dùng vẫn được giữ; chưa hứa tự replay khi restart.
