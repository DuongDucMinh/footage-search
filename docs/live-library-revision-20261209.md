# Kho video và tra cứu hai nguồn · Kiểm chứng lượt điều chỉnh

Ngày: 09/12/2026. Đây là báo cáo lịch sử của lượt sửa offline. Người dùng sau đó cho phép bật lại VPS và kiểm thử video thật; xem [kết quả ngày 10/12](live-real-test-20261210.md) cho source, test và trạng thái vận hành mới nhất. [Spec hiện hành](specs/004-live-camera-demo.md) · [UX](live-camera-ux.md) · [Tự khởi động](live-startup.md).

## Nhu cầu đã chốt

- **Kho video** có hai hành động: Nạp video có sẵn / Thu trực tiếp. Camera preview, cấu hình, bắt đầu/dừng và quản lý phiên nằm trong Kho.
- Phiên live kết thúc vẫn nằm trong Kho và được chọn xem/tra cứu về sau, kể cả sau restart. Media/caption/index live tiếp tục ở cloud; cache local chỉ giữ metadata danh mục và spool tạm chưa ACK.
- **Tra cứu** có hai checkbox, mặc định cùng chọn: Video đã nạp / Video thu trực tiếp. Chọn riêng một nguồn hoặc cả hai đều hợp lệ; không chọn nguồn thì không gửi query.
- Cùng bộ lọc và criteria, xếp hạng chung; snapshot mọi phiên live được chọn chốt trước parse. Điều hướng sang Tra cứu không tự dừng camera.
- Dừng tất cả dịch vụ, không bật lại VPS trong lượt sửa; chỉ dọn video tổng hợp do agent tạo, giữ dữ liệu người dùng.

## Dừng dịch vụ và dọn dữ liệu thử

Đã dừng app local và tunnel; dừng backend live do lượt triển khai trước tạo, sau đó tắt VM `footage-ollama`. Kiểm tra cuối: VM **TERMINATED**, không có tiến trình app/tunnel cần dùng và các cổng local 8765, 8771, 11435, 18771 cùng fixture 18765/18766 đều đóng. Không khởi động lại VM, không triển khai source mới lên VPS trong lượt này.

Đã xóa đúng 5 phiên cloud đã xác minh là synthetic:

| Session ID | Nguồn thử |
| --- | --- |
| `734a44f075774f71a886916c74d58c15` | Ảnh vẽ/video tổng hợp, lần thử chưa hoàn tất |
| `a20907231e9c4d32bc019e7541322f1b` | Qwen smoke tổng hợp |
| `971693d5aa854c758b25971d906c3003` | Qwen smoke tổng hợp |
| `a33642a160a240269ee5d9ff9b782d10` | Chrome fake camera |
| `5ae1b6280dfa495da4115f220dcdea12` | Chrome fake camera |

Đã dọn hai spool local tương ứng còn tồn tại và artefact video/ảnh/fixture cũ trong các thư mục tạm của lượt thử trước. Phiên **TRO-1** (`dbc857aefa2b44a9a161d688c1dfbfcb`) của người dùng được giữ ở cloud và local spool. Để phản ánh yêu cầu dừng toàn bộ, phiên được đánh dấu `stopped_partial`; raw chưa ACK không bị xóa. Điều này không có nghĩa toàn bộ phần đã quay đã lên cloud hoặc đã lập chỉ mục.

## Sự cố được phản ánh và chẩn đoán

Khi tiếp nhận “live backend is unavailable”, VM vẫn RUNNING và tiến trình tunnel/app cũ còn xuất hiện; probe cả forward 18771 và 11435 đều timeout. Một kết nối SSH/IAP mới vẫn truy cập được VPS để dọn dữ liệu/dừng dịch vụ. Chưa có bằng chứng đủ để kết luận nguyên nhân gốc của timeout là Wi-Fi, phiên SSH hay dịch vụ phía sau. Không ghi lỗi này thành một kết luận đã xác minh về model hoặc chất lượng retrieval.

Đã thêm [check-live.py](../scripts/check-live.py): chỉ đọc config backend và tags Ollama, phân biệt thiếu biến môi trường, connection refused, timeout, HTTP/auth, thiếu API/protocol mới hoặc model tag. Không gọi inference hoặc khởi động camera/VM/app/tunnel. Khi toàn bộ dịch vụ đã tắt, lệnh báo đúng hai cổng chưa lắng nghe và trả exit1; đây là trạng thái mong đợi trước khi người dùng tự chạy dịch vụ.

Backend protocol2 mới cần được đồng bộ từ source local trước khi người dùng tự bật theo [live-startup.md](live-startup.md). Tính năng không dựa vào tunnel do agent để lại. Hướng dẫn giữ từng terminal, có SSH keepalive, preflight trước app và lệnh dừng rõ ràng.

## Mã và hợp đồng đã đổi

`GET /api/library` trả danh mục namespaced và availability/warnings. `/api/search` nhận `source_types`/`source_keys`, giữ tương thích `clip_id`, natural scope, progress, trace và coverage upload. Cloud đọc snapshot đa phiên trong một read transaction, local parse criteria một lần rồi dùng cùng bộ điều kiện cho hai nhánh. Phiên/clip có ID thô trùng nhau không bị gộp. Bộ lọc thời gian giữ `recorded_at` chưa biết là chưa biết; giờ tạo phiên không được tự coi là giờ bắt đầu media.

Health thành công không còn bị hiểu nhầm unavailable do cloud không trả trường `available`; protocol cũ có thông báo cập nhật source. Caption `unknown`/phân tích lấy mẫu một phần không bị coi như mất kết nối cloud. Metadata đã xóa không hồi sinh từ cache hoặc thư mục phiên cũ sau restart. Startup không replay hoặc đọc raw media; chỉ đọc metadata theo yêu cầu danh mục. Candidate queued của phiên đã dừng được bỏ trước inference, không tạo caption muộn hoặc sửa media đã publish.

Source chưa commit, trên HEAD `79bf514`; bảo toàn các diff retrieval/benchmark khác đang có. Hash của 24 file package/source (tên tương đối + nội dung, loại trừ cache Python) ở bản kiểm chứng: `abe6a499f3713108d28f260dad14fac87a3111c8debcfae52ea3b5b63d4a734f`. Hash này không bao gồm tài liệu, script doctor hoặc test; VPS đang tắt và chưa đồng bộ sang hash này.

## Kiểm thử API và hồi quy

Root chạy `.venv/bin/python -m pytest -q`: **144 passed in 4.23s**. Baseline khi bắt đầu lượt điều chỉnh: **129 passed**. `git diff --check`, `node --check footage_search/static/app.js` và kiểm tra link tài liệu đạt.

Các ca mới gồm:

- Upload-only/live-only/both, không chọn nguồn, source_key và legacy clip_id, cùng ID thô ở hai kho.
- Parse criteria một lần, chốt snapshot trước parse, pin cả version và cutoff; lọc thời gian và scope chung; tổng coverage không đếm live hai lần.
- Hai FastAPI app thật nối qua TestClient trong cùng tiến trình, model/media giả lập: catalog → health protocol2 → cloud snapshot → tìm cả upload và live. Ca này đã phát hiện lỗi contract bị fake health đơn giản che khuất.
- Backend mất kết nối: both giữ kết quả upload và cảnh báo chưa tìm phần live; live-only trả lỗi rõ. Không suy ra “không tìm thấy ở cả hai” khi chưa tìm được cloud.
- Xóa metadata cache, xóa phiên đã recovered rồi restart/offline, HTTP Range/206 không hồi quy.
- Restart với candidate queued của `stopped_partial`: không gọi model, không publish muộn; published media và raw fixture tách biệt vẫn nguyên; chỉ candidate chưa xuất bản được đánh dấu hết hạn.
- Doctor có 4 ca offline phân biệt cấu hình, refused/timeout, auth/protocol và capacity; không có gọi `/api/chat` hoặc lệnh VM.

## Kiểm thử UI

UI/UX chạy Chrome với API và camera giả lập, không dùng app/data thật hoặc VPS:

- Hai checkbox mặc định bật; chọn riêng upload gửi đúng `source_types`; bỏ cả hai bị ngăn. Response cũ bị loại sau đổi nguồn dù chưa gửi query mới.
- Dropdown chỉ có video thuộc nguồn đang chọn. Từ upload-only, bấm Tra cứu trên thẻ live chọn đúng `source_keys` của phiên.
- Thu trong Kho rồi sang Tra cứu: fake track vẫn live, chunk tăng 1→2, frame tăng 10→22; dừng và reload vẫn thấy thẻ đã thu.
- Snapshot số nguyên được hiển thị đúng `v1 đến 00:05`; viewport390×844 không tràn ngang, không có page error.

Browser/server/script fixture đã được đóng/dọn. Đây là kiểm thử UI/API mock kết hợp với kiểm thử API thật trong tiến trình, không phải một lượt end-to-end trên VPS thật cho bản giao diện mới.

## Giới hạn và bước chạy tiếp

Không quay webcam vật lý, không gửi footage lớp và không kiểm tra lại VPS/model thật trong lượt sửa này vì người dùng yêu cầu tắt toàn bộ. Không có cam kết mới về độ trễ, recall cho 60 người hoặc phiên dài. Phần video live đã ACK và công bố có thể xem/tìm lại khi người dùng tự mở cloud; raw chưa ACK được giữ nhưng chưa tự replay sau restart.

Bước của người dùng: đồng bộ backend source mới, bật backend/tunnel/app theo [hướng dẫn tự khởi động](live-startup.md), chạy preflight, rồi thao tác trong Kho video. Không cần cài một app local thứ hai.
