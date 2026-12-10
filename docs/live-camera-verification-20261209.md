# Kiểm chứng demo camera trực tiếp · 09/12/2026

Ghi chú sau phản hồi người dùng: đây là bằng chứng của bản demo đầu, không phải trạng thái dịch vụ hiện tại. App/tunnel/backend/VPS đã được dừng theo yêu cầu; 5 phiên và artefact synthetic đã được dọn. Phiên TRO-1 cùng spool người dùng được giữ. Giao diện/danh mục/tra cứu đã được điều chỉnh theo [spec hiện hành](specs/004-live-camera-demo.md); hash và phép đo bên dưới thuộc bản trước lần điều chỉnh đó.

## Phạm vi và trạng thái

Đã triển khai tính năng trong **một ứng dụng** có upload và camera. Chủ phiên điều phối PM, UI/UX thiết kế và triển khai controls/player, Software Engineer triển khai backend, Tester kiểm chứng độc lập. [Spec 004](specs/004-live-camera-demo.md), [kế hoạch](../.claude/plans/live-camera-cloud-demo.md), [UX](live-camera-ux.md), [cách chạy](setup.md#demo-camera-trực-tiếp).

Base khảo sát là HEAD `79bf514`, bàn giao dưới dạng working tree chưa commit. Checkout có sẵn thay đổi không thuộc tính năng này, đặc biệt retrieval và benchmark; không revert các thay đổi đó. Không coi mọi diff đang có là sản phẩm của lượt live.

Đã đối chiếu 24 tệp source/package trên Mac và bản triển khai VPS bằng cùng thuật toán SHA-256: `bcd7be22b2cf7ad42f99c6f820c20a7d6ac6f43f5877a8aa9018f8b057d8cc80`. Hash bao gồm tên tương đối và nội dung, loại trừ cache Python và metadata AppleDouble của thao tác tar; không bao gồm DB/media hoặc test fixtures.

Code mới tập trung ở `footage_search/live/`, tích hợp trong `app.py` và static hiện tại. Kho upload giữ hợp đồng cũ; live có store trên VPS, spool local, stream segmenter, latest-frame pipeline, rate/cooldown/fair admission, durable candidate queue và snapshot search. Không thêm app local hoặc môi trường local thứ hai.

## Kiểm thử tự động

- Baseline trước sửa: **99 passed** với `.venv/bin/python -m pytest -q`.
- Bản cuối: **129 passed**, trong đó **30 live tests**. Root chạy lại suite chung: **129 passed in 4.39s**. Đã có ca hồi quy giữ nguyên track qua các frame 200 ms và biên cửa sổ, chỉ tách epoch sau gap; lỗi khởi tạo spool live vẫn để upload/search sử dụng được.
- `node --check footage_search/static/app.js`, compile/import Python và `git diff --check` đạt tại thời điểm kiểm tra.

Các test mới đi qua store, API hoặc worker/pipeline theo lớp sở hữu hành vi. Các ca chính gồm watermark video khác watermark phân tích, cửa sổ liên tiếp, query N không nhận dữ liệu N+1, frame mới nhất, 60 track công bằng/giới hạn queue, retry media/candidate sau mất ACK, phục hồi candidate persisted, stop có deadline, bằng chứng rời mốc không gộp thành match, quota không xóa dữ liệu cũ.

Hồi quy upload khi live backend không khả dụng đi qua upload route, hàng đợi worker thật, claim/publish và search; chỉ thay bước xử lý model/video đắt tiền bằng fixture trong test. Đây không phải bằng chứng toàn bộ ingest YOLO/Qwen của file mới đã đo lại trên video thật.

## Chrome dùng camera giả lập

UI/UX chạy Chrome headless với fake-device flags trong profile cô lập, không dùng webcam vật lý:

- Thu 1280×720 ở 15 FPS; frame/chunk nhận phản hồi thành công, dừng tạo các segment và timeline xem được.
- Query fixture có một thẻ, hiển thị snapshot/version, crop tải được; sau proxy Range fix, player `currentTime=1.0s ±0.1` cho bằng chứng tại giây 1. HTTP/page errors bằng 0.
- Viewport 390×844 không tràn ngang; phím mũi tên chọn nguồn, Tab tới Dừng, Enter gửi tìm, Escape đóng dialog và focus trở lại đúng card.
- Quota ACK `stop_capture=true` dừng và hoàn tất các chunk đã spool; HTTP507 giữ các chunk chưa ACK, hiện thao tác retry. Test giả lập xác nhận camera ngừng và queue chưa ACK không bị mất.

Ảnh và script tại `/private/tmp/footage-live-ux-*`, `/private/tmp/footage-live-ux-evidence-seeked.png`, `/private/tmp/footage-live-ux-mobile-dialog.png`; ngoài Git và có thể bị hệ điều hành dọn.

## VPS và đường chạy thật

VPS `footage-ollama` được bật trong lượt triển khai, không restart/thay đổi Ollama. Preflight: `g2-standard-4`, NVIDIA L4 khoảng 23 GB VRAM, boot disk 29 GiB hiển thị, còn khoảng 19 GiB. Backend app mới lắng nghe **127.0.0.1:8771**, dữ liệu tại `~/footage-live/runtime`; tunnel Mac nhận tại 18771, Qwen tại 11435. Gói triển khai chỉ chứa mã và manifest, không chuyển kho upload, footage cá nhân hoặc credentials.

Ubuntu thiếu ensurepip khi tạo venv; đã tạo venv không pip và bootstrap bằng [script chính thức của PyPA](https://pip.pypa.io/en/stable/installation/#get-pip-py), chỉ trong `~/footage-live/venv`. Không cài vào Python hệ thống hoặc thay runtime Ollama. Backend chạy từ source trong `~/footage-live/app`; dừng/khởi động lại chỉ PID backend live do lượt này tạo để nhận source mới.

### Caption và tra cứu thật trên dữ liệu tổng hợp

Tạo ảnh người vẽ đơn giản áo đỏ/quần đen và video H.264 6 giây trên Mac, gửi qua tunnel vào backend thật. Job dùng Qwen thật, media/candidate lưu filesystem VPS, sau đó đóng cửa sổ 0–5 giây và query BM25 “Tìm người mặc áo đỏ”.

| Phép đo | Quan sát |
| --- | --- |
| Lượt đầu đến publication | 16,3 giây, gồm thời gian model khởi động; một quan sát |
| Lượt sau đến publication | 4,179 giây; một quan sát khi model đã dùng trước |
| Query lượt sau | 0,341 giây, một câu thử/lượt; không phải p95 |
| Kết quả | 1 thẻ match áo đỏ, snapshot đến 5 giây, seek 1 giây |
| Media | Video tải lại có SHA-256 giống byte video đã gửi; stop trả stopped |

Caption có mô tả đúng áo đỏ/quần đen và thêm nhận định về đồ vật đỏ mà hình vẽ không xác lập rõ. Không dùng phép thử này để kết luận độ chính xác caption/grounding; nó chứng minh đường đi qua model/DB/index/media, còn chất lượng cảnh lớp cần kiểm chứng riêng.

Root còn gọi qua **app local thật cổng8765**, không đi trực tiếp cloud: query trả 1 thẻ, evidence seek 1000 ms, request `Range: bytes=0-127` nhận HTTP206/128 bytes và đúng Content-Range. Đây là ca phát hiện và sửa lỗi proxy làm browser không tua được.

### Thu camera giả lập qua detector thật và VPS thật

Root mở Chrome fake device trên app local đã cấu hình VPS; dùng YOLO thật với pattern tổng hợp, không fake đường chunk/media/detector/backend:

- 71 frame requests và 8 video chunks thành công, không lỗi HTTP hoặc JavaScript.
- Trong hai lượt thu khoảng 14 giây, timeline đã có 4–5 đoạn video có thể mở trước khi dừng; watermark phân tích 5 giây. Lượt cuối sau sửa MPS/track cũng không có lỗi. Pattern không có người, detector không tạo candidate; không dùng lượt này để chứng minh caption cho người.
- Sau dừng: 8 segment phủ đến 14,35 giây, trạng thái stopped, spool local 0 byte, không có detector error. Chuyển lại nguồn upload thành công trong cùng app.

Script/kết quả tại `/tmp/footage-live-browser-test/real-vps-smoke.cjs`, `/tmp/footage-live-real-vps-browser.json` và `/tmp/footage-live-vps-smoke/result.json`, ngoài Git. Các phiên thử được gắn tên SYNTHETIC để phân biệt với dữ liệu người dùng.

## Chưa nghiệm thu

Chưa mở webcam vật lý, chưa gửi footage lớp và chưa đo lớp 60 người, phiên 15/30 phút hoặc drift dài hạn. Chưa chứng minh p95 lag ≤15 giây, p95 query ≤10 giây hoặc tỷ lệ người nhìn rõ có caption trong 60 giây. Kết quả fixture 60 track là kiểm tra admission/fairness, không phải 60 người thật.

Tốc độ/coverage phụ thuộc góc máy, kích thước crop, MPS/CPU, uplink và Qwen cùng tải query. Cấu hình đầu 2 crop/giây, burst1, cooldown6 giây có thể bỏ mẫu để giữ độ tươi; giao diện hiển thị mốc của phần dữ liệu đã chọn, không tuyên bố kiểm tra đầy đủ lớp. Live đã dùng chung cách chọn device với worker upload để ưu tiên MPS trên Mac và tôn trọng `FOOTAGE_DEVICE`.

## Vận hành khi bàn giao

Tại bàn giao bản đầu, app local, tunnel và backend/VPS đã được để chạy để người dùng thử. Sau phản hồi “live backend is unavailable”, người dùng yêu cầu dừng tất cả và tự khởi động; các dịch vụ hiện đã dừng và VM được xác nhận TERMINATED. Không tự mở camera hoặc bật lại dịch vụ. [Hướng dẫn tự khởi động và đồng bộ source mới](live-startup.md) thay cho việc dựa vào phiên tunnel từ lượt trước.
