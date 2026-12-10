# Thiếu shirtless TRO-1 và thẻ trùng TRO-2 · 11/12/2026

## Nguyên nhân

Lượt sửa trước khôi phục được shirtless explicit trong caption TRO-2 nhưng chưa kiểm tra đủ hai vấn đề người dùng nêu tiếp theo.

TRO-1 có ảnh crop tại 5.859 ms và 17.860 ms nhìn rõ lưng để trần. Caption cũ chỉ ghi `The person is wearing no visible garments. Appearance unclear.` Đây là lỗi nhận diện/caption, không phải thiếu đồng nghĩa. Không được sửa bằng cách coi mọi câu “không thấy áo” là shirtless; hidden torso, backless clothing và người ở nền vẫn cần giữ unknown.

TRO-2 có 19 observations, raw ByteTrack ID đều là 1. Observation đầu 255 ms dùng scoped ID kết thúc `:1:255`, phần còn lại từ 1.322 ms dùng `:1:1322`. Pipeline cũ tách identity khi khoảng cách timestamp vượt `TRACK_GAP_MS=500`, dù ByteTrack chưa đổi ID. Queue latest-frame và thời gian YOLO có thể tạo khoảng trống này; đây không phải bằng chứng người đã rời/chuyển danh tính. Kết quả gom theo scoped track nên tạo hai thẻ shirtless tại 255 và 79.464 ms.

## Thay đổi

- Live track dùng generation UUID cho mỗi pipeline và raw tracker ID. First-seen giữ riêng cho fairness. Không dùng khoảng trống wall-clock để reset identity. Raw ID khác, session khác hoặc pipeline generation khác vẫn độc lập; không nhận diện/gộp người bằng camera, màu áo, khuôn mặt hay vị trí gần nhau.
- Dữ liệu legacy đúng định dạng session/raw/timestamp dùng alias search-only theo session/raw. Điều này dựa trên hợp đồng phiên cũ tạo một pipeline duy nhất và không resume sau restart. Không ghi lại track ID cũ; chỉ chọn một observation tốt nhất cho thẻ, không cộng thuộc tính giữa các mốc.
- Prompt caption thân trên nêu rõ góc nhìn từ sau: lưng/vai thực sự để trần cũng là bằng chứng. Hidden torso hoặc trang phục hở lưng chưa phân định vẫn unknown.
- Có công cụ maintenance `scripts/review-live-upper-body.py --session SID --evidence EID`: mặc định dry-run, `--apply` công bố review đã xác minh. Cần môi trường có extra vision/test (OpenCV), `LIVE_BACKEND_URL`, `FOOTAGE_OLLAMA_URL` và token nếu backend có cấu hình token. Dùng Qwen hiện có, không tải model mới. Ảnh toàn cảnh có bbox đánh dấu và crop cùng mốc được gửi tới cùng VPS Qwen đang dùng.
- Review lưu trong `evidence_reviews`, có hash ảnh, model, prompt version và target ownership. Mỗi review mới tăng session version nhưng không tăng watermark thời gian. Snapshot cũ không nhận review mới; API evidence cũng đọc đúng version. Crop legacy/overlap cần toàn cảnh cùng hash và xác nhận đúng người. Caption/facts/track gốc giữ nguyên; unknown không tạo fact shirtless.
- Chunk/whole retrieval và exhaustive đọc cùng review có version. Search không tự gọi model ảnh hoặc thay đổi kết quả đã pin; review là thao tác maintenance có chủ đích.

## Kiểm chứng và áp dụng

QA độc lập: 300 tests đạt trong 7,35 giây, gồm 11 review tests. Chốt thêm ca generation UUID toàn chữ số không được nhận nhầm là ID legacy bằng prefix `g`; root chạy lại toàn bộ `.venv/bin/python -m pytest -q`: **301 passed trong 8,04 giây**. Các ca bao gồm cùng raw ID sau khoảng trễ >500 ms, khác raw ID/generation, hai review cùng raw ID chỉ có một thẻ, hai raw ID có bbox giống nhau không được gộp, snapshot cũ/mới và BM25/exhaustive whole/chunk. Kiểm tra API evidence giữ đúng version, hash sai/target không xác nhận bị từ chối, unknown không tạo fact.

Dry-run rồi apply đúng hai evidence TRO-1 trên Qwen VPS hiện có: crop + toàn cảnh đánh dấu mục tiêu đều được model xác nhận `match`, `target_confirmed=true`. Review công bố ở v15 và v16, watermark TRO-1 vẫn 70.000 ms. Đây là hai mốc đã xem ảnh để đối chiếu, không phải quét/re-caption toàn video hoặc cập nhật mọi caption unknown. Snapshot v14 vẫn trả 0 kết quả shirtless như dữ liệu cũ; snapshot v16 trả 1 thẻ. Backup trước triển khai: `~/footage-live/runtime/backups/before-shirtless-tracks-20261211.sqlite3`.

Sau áp dụng app/backend, truy vấn thật “tìm người không mặc áo” chọn cả upload/live và toàn bộ 12 nguồn trả **2 thẻ, mỗi camera một thẻ**:

- TRO-1: 5.859 ms, alias raw ID 4, 1/1 match, snapshot v16.
- TRO-2: 255 ms, alias raw ID 1, 1/1 match, snapshot v22; bằng chứng 79.464 ms không tạo thẻ thứ hai của cùng track.

Chrome headless gửi query qua form với hai checkbox nguồn mặc định: 2 thẻ 100%, một TRO-1 và một TRO-2, đã tìm 12/12 nguồn, không page error. GET evidence xác nhận track alias ở thẻ và evidence nhất quán; related observations không lấy raw ID khác. Không mở webcam hoặc thu phiên mới để kiểm tra.

Đối chiếu readonly với backup: 58 observations (kể cả caption/facts/track ID) và 89 segments không đổi; các trường session ngoài version không đổi. DB chỉ thêm 2 review và tăng version TRO-1 từ 14 lên 16. App/backend/tunnel/Ollama/VM giữ hoạt động cho người dùng; chỉ restart các process được phép khi runtime rảnh. Không đưa footage/ảnh/caption đầy đủ vào Git, không xóa TRO-1/TRO-2.

LIVE-27/28 đạt trong phạm vi kiểm chứng trên. Việc raw ByteTrack ID thực sự đổi do mất bám/chuyển mục tiêu vẫn có thể tạo track khác; bản sửa không khẳng định nhận diện một người duy nhất xuyên nhiều raw ID, camera hoặc phiên. Chưa kiểm chứng camera vật lý/lớp 60 người trong lượt này.
