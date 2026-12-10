# Video live liền mạch và truy vấn TRO-2 · 11/12/2026

## Vấn đề đã xác minh

Người dùng muốn mở video live như một video thông thường, không chọn từng đoạn 2 giây. Giao diện cũ lấy manifest segment rồi thay `video.src` theo từng đoạn; thanh seek và duration là của từng đoạn. Segment vẫn cần cho thu/lưu realtime, nhưng không phải cách trình bày video cho người xem.

Đồng thời truy vấn “người không mặc áo” không trả TRO-2 trong lúc đã có watermark. Đọc DB cloud ở chế độ readonly cho thấy TRO-2 có 19 observations đã công bố, v22, cutoff 105.868 ms, video đã lưu 105.933 ms. Replay riêng TRO-2 qua app cũ trả 0 kết quả dù selected=1/searched=1: phiên không bị bỏ khỏi phạm vi.

Hai lỗi semantic độc lập:

1. Một lượt parse thật biến “người không mặc áo” thành tiêu chí chỉ “người”, mất đặc điểm cần tìm.
2. Caption đã có câu trực tiếp `The person is shirtless.` nhưng facts cũ chỉ còn phụ kiện hoặc rỗng. Parser facts cũ hỗ trợ hành động wearing/holding/carrying, không giữ trạng thái thân trên này; BM25 chunk dùng facts nên không tìm lại được bằng chứng đã có.

Mốc sẵn sàng là cửa sổ đã kết thúc/công bố theo chính sách lấy mẫu. Không có nghĩa mọi frame/người/thuộc tính đều đã được mô tả. Trường hợp này có bằng chứng explicit từ rất sớm; lỗi nằm ở bảo toàn ý định và bằng chứng, không phải kết luận rằng mọi watermark đều sai.

## Thay đổi

- Player Kho video dùng một MP4 có timeline toàn phiên, native seek/pause/fullscreen; bỏ nút/chuyển từng segment. Trong lúc còn thu, mở một snapshot của prefix video đã lưu; không âm thầm đổi nguồn bên dưới người đang xem.
- Backend có `/video/manifest` và `/video?through_ms=...`, ghép bằng FFmpeg concat stream-copy, không mã hóa lại hoặc xóa segment gốc. Cutoff phải đúng biên liên tục đã commit; thiếu media trả lỗi, không nối qua gap.
- URL có cutoff/fingerprint bất biến, ETag và Range. Cache dẫn xuất nằm trên backend, FileLock ngăn build trùng; TTL/LRU chỉ dọn cache cũ không có lease đang truyền. Giới hạn 32 bản/2 GB và disk reserve vẫn được giữ; khi mọi cache còn nóng/đang dùng, trả 507 có thể thử lại. URL cũ có thể dựng lại từ segment gốc.
- Proxy local stream từng 256 KiB thay vì giữ cả file MP4 trong RAM Mac; giữ Range/If-Range/Content-Range/ETag và đóng kết nối sau truyền.
- Evidence ưu tiên URL toàn phiên, seek bằng offset tuyệt đối; URL segment cũ giữ cho tương thích.
- `upper_body.py` bảo toàn truy vấn shirtless, phân biệt với phủ định màu/loại áo. Fact `appearance: shirtless` chỉ được thêm từ câu explicit về đúng người. Accessories-only, torso bị che hoặc “no visible garments” vẫn unknown. Thấy áo rõ là mismatch; dữ kiện mâu thuẫn là unknown.
- Facts cũ được bổ sung khi đọc từ caption explicit, không sửa caption/facts đã lưu hoặc bắt xử lý lại video. Cả BM25 và exhaustive dùng cùng quy tắc cho trạng thái này; các điều kiện khác giữ cơ chế hiện tại.
- Prompt caption nhắc mô tả rõ khi thân trên nhìn thấy và để trần; không suy từ việc áo không xuất hiện trong crop.

## Kiểm chứng source/fixture

QA độc lập: **258 passed in 7,19s** trên working tree hiện tại. Không coi các thay đổi caption/target/bag khác có sẵn là do lượt sửa này tạo.

Các ca bắt buộc gồm parse trả generic person, explicit shirtless với facts legacy không rỗng, body bị che/omitted, phủ định màu áo/đảo nghĩa, mâu thuẫn, kết hợp phụ kiện, và hai phiên live với snapshot/version được pin. BM25 mặc định và exhaustive đều trả đúng phiên mới trong fixture; không gộp thuộc tính rời mốc.

Media API test decode/seek qua ba segment, byte/suffix Range, invalid cutoff, missing media, snapshot cũ khi có segment mới. Cache test xác minh eviction bản cũ, lease ngăn xóa file đang dùng và dựng lại URL cũ. Proxy test xác minh read có giới hạn và header 416.

UI/UX dùng MP4 tổng hợp trong Chrome (không webcam): một video 6,23 giây, seek 2,75s/4,6s xuyên ranh giới đoạn và evidence tới 3,7s, không có nút chunk hoặc page error. Đây là bằng chứng synthetic, không phải xem video riêng của người dùng trong lượt QA.

## Đối chiếu dữ liệu thật và triển khai

Nguồn kiểm tra thật là snapshot readonly của caption TRO-2, giữ ngoài Git. Text parse qua Qwen trên VPS với source mới trả đúng `không mặc áo / shirtless`. Replay caption thật vào SQLite tạm, không gọi model để chấm lại ảnh: BM25 và exhaustive đều trả 2 track của TRO-2, bằng chứng ở 255 ms và 79.464 ms. Không tái ingest hoặc đổi DB thật để tạo kết quả.

Người dùng đã cho phép restart riêng app/backend để áp dụng. Trước restart, controller drain xác nhận không có camera/upload/request ingest đang chạy; giữ nguyên VM, Ollama và tunnel. Đã tạo SQLite backup `~/footage-live/runtime/backups/before-playback-shirtless-20261211.sqlite3` trên VPS trước cập nhật. Log/caption/ảnh/video riêng không đưa vào Git.

Đã áp dụng source trên app Mac và backend VPS, restart riêng hai process sau khi được phép. Lần khởi động backend đầu tiên gặp port chưa được nhả hoàn toàn; kiểm tra lại không còn listener rồi khởi động thành công, không kill process không rõ chủ sở hữu. Controller hiện `running`, app/tunnel đúng process được quản lý, `shutdown_requested=false`, không có operation/upload/camera đang chạy tại lúc kiểm tra cuối. Giữ app, backend, tunnel, Ollama và VM hoạt động cho người dùng tiếp tục test.

Kiểm tra thật qua app sau triển khai:

- Chỉ chọn TRO-2: truy vấn “người không mặc áo” giữ criterion `không mặc áo`, trả 2 track tại 255 ms và 79.464 ms, snapshot v22, không có warning; khoảng 3,74 giây ở lần kiểm tra này.
- Chọn cả TRO-1/TRO-2: vẫn trả 2 kết quả TRO-2, pin lần lượt v14/v22; khoảng 0,85 giây ở lần kiểm tra này. Đây là số đo đơn lẻ, không phải benchmark hoặc cam kết latency.
- Manifest TRO-2 trả cutoff video 105.933 ms, MP4 15.843.285 byte. Byte Range `0-127` trả HTTP 206 với đúng 128 byte và Content-Range. Evidence ở 79.464 ms trỏ URL toàn phiên, giữ offset tuyệt đối.
- Chrome headless mở chính thẻ TRO-2 trong Kho video: native duration 105,933333 giây, seek 2,75 / 79,464 / 103,5 giây đều decode được (`readyState=4`), không đổi `src`, không có media/page error. Dialog chỉ có nút Đóng, không còn nút chunk. Không mở camera, tạo phiên mới hoặc lưu ảnh riêng tư để kiểm tra.
- Đối chiếu SQLite readonly với backup trước restart: toàn bộ các cột gốc của `sessions` (2 dòng), `observations` (58 dòng) và `segments` (89 dòng) giống nhau. Ollama vẫn HTTP 200. Không xóa/re-caption/tái ingest TRO-1/TRO-2 hay segment gốc.

LIVE-25/26 đạt trong phạm vi regression suite và các kiểm tra trên. Chất lượng triển khai đã kiểm tra hợp đồng backend/proxy/UI, dữ liệu legacy, Range/cache/lease và snapshot. Không coi lượt này là kiểm chứng độ phủ lớp 60 người hoặc thử bền camera vật lý; người dùng cần tải lại trang đang mở để nhận JavaScript mới.
