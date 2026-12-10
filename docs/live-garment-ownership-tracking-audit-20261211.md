# Gán nhầm trang phục và bbox playback · 11/12/2026

Trạng thái: **đã triển khai và áp dụng; backfill TRO-1 còn một phần không nối được**. Phần điều tra và phương án bên dưới là căn cứ ban đầu; kết quả thực tế và giới hạn được ghi ở cuối tài liệu.

## Bằng chứng hiện tại

Tái hiện qua `/api/search`, query `tìm người mặc đồ đen`, chọn live: 5 thẻ TRO-1 khớp 1/1. Đọc ảnh và evidence tại 20.661, 28.062, 45.863 và 47.664 ms:

| Mốc | Đối chiếu ảnh với caption/facts |
| --- | --- |
| 20.661 ms | Áo khoác đen treo trên ghế, người mặc áo xanh lá. Caption gán cả áo khoác thành `wearing`. Đây là lỗi ownership của trang phục, dù vật nằm trong bbox người. |
| 28.062 ms | Người mặc áo trắng và quần đen nhìn thấy được. Khớp đồ đen có thể hợp lệ theo nghĩa hiện tại: ít nhất một món đang mặc có màu đen. Không được sửa bằng cách mặc định đồ đen chỉ là áo hoặc cả bộ đều đen. |
| 45.863 ms | Crop nhìn rõ lưng để trần nhưng caption ghi `wearing a black shirt`. Đây là mô tả ảnh sai, không phải chỉ thiếu từ đồng nghĩa. |
| 47.664 ms | Crop gần như chỉ có áo khoác treo, bbox sát mép ảnh; caption vẫn gán áo đen cho mục tiêu. Không đủ căn cứ xác nhận người đang mặc món đó. |

Thẻ 1.459 ms cũng xuất hiện trong API ở lượt tái hiện này; chưa xem ảnh để kết luận đúng/sai. Không suy kết luận từ các thẻ khác sang thẻ này.

Quy tắc tìm hiện tại tin fact `wearing` trong caption. Grounding chủ yếu đối chiếu trích dẫn có trong caption; không chứng minh caption đúng với pixel. Review shirtless trước đó chỉ bổ sung một thuộc tính, không có hợp đồng thu hồi fact trang phục sai ở mốc khác. Phủ định áo đen cũng không đồng nghĩa phủ định quần đen.

Về bbox live, evidence TRO-2 ở 255 ms trả đúng **3 bbox tại 255 / 1.322 / 7.456 ms**, trong khi URL video toàn phiên dài 105.933 ms. Đây không phải dữ liệu theo dõi liên tục. Các lỗi source đã xác minh:

- `live/pipeline.py` chỉ gửi bbox của candidate được chọn để sinh caption; refresh mặc định mỗi track 6.000 ms. Không có stream/bảng bbox độc lập với caption.
- `live/routes.py` lấy observations đã có caption cùng track trong khoảng ±12 giây quanh evidence để tạo `track`.
- `static/app.js::trackingBox` chỉ nội suy khi hai sample cách nhau tối đa 500 ms, nếu không chỉ hiển thị gần sample ±180 ms. Vì vậy các sample cách nhau 6 giây tạo chớp/tắt box.
- Upload đã lưu detections khoảng 6 Hz trong `tracks.json` trước gate caption. Tuy nhiên `visuals.playback_track` chỉ trả interval chứa evidence; worker còn chia scoped ID khi gap >500 ms. Đây là vấn đề riêng của upload, không được suy là đã sửa bởi thay đổi live trước đó.

Việc sửa namespace track ở lượt trước giải quyết thẻ bị tách do ID, không bổ sung bbox chưa từng lưu. Dữ liệu không có bbox không đồng nghĩa người đã mất dấu. Ngược lại cũng không được giữ bbox cũ xuyên đoạn dài để tạo cảm giác vẫn theo dõi được.

## Phương án 1 · Chứng minh đúng người đang mặc món đồ

1. Giữ nghĩa query ổn định: đồ đen là món trang phục đang mặc màu đen, áo đen chỉ phần áo, cả bộ đen là yêu cầu riêng. Hiển thị món làm bằng chứng, ví dụ `quần đen`, để người xem hiểu thẻ áo trắng vì sao khớp.
2. Thêm bước xác minh ảnh cho bằng chứng trang phục chưa được xác nhận, dùng toàn cảnh đánh dấu đúng bbox + crop tại cùng timestamp. Kiểm tra mục tiêu có thật sự nhìn thấy, vùng cơ thể, màu và quan hệ mặc; áo trên ghế, áo đang cầm và người cạnh không được xem là đang mặc. Có sẵn `caption_scene_marked` cho pilot; live scheduler hiện vẫn gọi crop-only. Contextual prompt là biện pháp cần thử, không phải bảo đảm model luôn đúng.
3. Đặt bước tốn VLM sau truy xuất và chọn ảnh tốt, dùng ngân sách hữu hạn và cache theo hash ảnh/mục tiêu/model/prompt. Không tăng caption cho mọi frame hoặc chạy lại model ảnh với mọi query. Bằng chứng hết ngân sách/chưa rõ giữ `unknown`; không hiển thị như match đã xác minh ảnh. Đo cả chất lượng và độ trễ đầu tiên/cache hit cùng tải live.
4. Mở rộng annotation có version để **loại bỏ/thay thế fact sai trong phạm vi cùng evidence và vùng trang phục**, thay vì chỉ append fact shirtless. Caption/facts gốc giữ lại để audit; effective facts dùng cho cả index và grounding phải loại fact đã bị bác bỏ. Không phủ định mọi trang phục của người cởi trần: quần vẫn cần được đánh giá riêng. Không lấy kết luận ảnh tại 5 giây phủ định ảnh tại 45 giây.
5. Rà lại các evidence legacy bị ảnh hưởng ở TRO-1 bằng cùng quy trình, publish revision mới; không xóa video, blacklist camera/track hay sửa riêng theo câu query. Bbox sát mép, thiếu người nhìn thấy, ambiguity/overlap là tín hiệu chọn xác minh hoặc unknown, không tự nâng chất lượng của mọi live crop lên đầy đủ.

## Phương án 2 · Lưu đường đi bbox độc lập caption

1. Tại mỗi frame detector đã xử lý, lấy timestamp video, scoped track ID, bbox normalized, confidence và trạng thái quan sát. Lưu/gửi metadata riêng, mục tiêu ban đầu 4–6 Hz nếu máy đạt được; caption vẫn dùng sampling/budget hiện tại.
2. Gộp batch theo cửa sổ ngắn và lưu trên backend/VPS, chỉ spool tạm có giới hạn ở Mac đến khi ACK. Không gửi thêm crop hoặc chạy thêm Qwen chỉ để có bbox. Dùng định dạng compact/nén và retry idempotent; tránh một transaction SQLite cho mỗi bbox.
3. Công bố bbox metadata với tracking revision/watermark rõ ràng; định nghĩa lại ready nếu cần để không thông báo đã có đủ tracking khi mới có caption. Cùng timebase video, session/generation/track, không trộn revision. Metadata đến muộn không được âm thầm sửa kết quả đã pin.
4. Evidence API trả đường đi của track qua các khoảng hiện diện, thay vì giới hạn theo caption ±12 giây. Demo ngắn có thể tải toàn track; phiên dài dùng range/prefetch theo playhead để xem được toàn timeline mà không tải mọi track.
5. UI nội suy giữa những sample gần nhau của cùng track/revision. Khoảng thiếu ngắn có chính sách giới hạn rõ; khoảng dài/lost thật hiển thị thiếu dữ liệu và ngừng vẽ. Không tăng gap lên 6 giây hoặc giữ box cố định đến hết video. Bbox không phụ thuộc thời điểm VLM hoàn thành caption.

Ước tính lý thuyết: 60 người × 5 Hz = 300 bbox/giây. Nếu packed payload 20–40 byte/bbox thì khoảng 21,6–43,2 MB/giờ, **chưa gồm** transport/index/DB; JSON không tự có mức này. Cần đo batch nén và dung lượng thực trước chốt format. Đây là metadata nhỏ hơn luồng video; không cần giữ thêm mọi frame để vẽ bbox.

## Phục hồi dữ liệu cũ

- Upload: tận dụng `tracks.json`, trả các khoảng phù hợp và kiểm tra lại scope/epoch; không cần gọi VLM để lấy bbox.
- Live cũ: không thể tạo lại đường đi đáng tin cậy từ caption cách nhau 6 giây. Muốn overlay liên tục phải chạy lại detection/tracking trên video đã lưu, sử dụng weights hiện có; đây là backfill metadata, không phải re-caption toàn bộ. Chạy từng đoạn với spool tạm có giới hạn rồi ACK về cloud.
- Backfill tạo tracking revision mới. Raw ID của lượt chạy lại có thể khác; chỉ liên kết evidence cũ khi timestamp/bbox cho một anchor duy nhất, không gán cho người gần nhất khi mơ hồ. Crop sai mục tiêu/áo trên ghế không được hợp thức hóa bằng cách tự chuyển sang người bên cạnh. Giữ bản cũ để rollback và nêu rõ dữ liệu nào chưa phục hồi.

## Thứ tự và nghiệm thu đề xuất

Ưu tiên chất lượng evidence/fact trước, sau đó hợp đồng bbox + capture/API/player, rồi backfill TRO-1/TRO-2. Xác minh upload tiếp tục hoạt động khi live lỗi; không kéo chung việc sửa classifier vào pipeline upload đang dùng mà thiếu regression.

| Ca | Kỳ vọng |
| --- | --- |
| Áo xanh lá, áo đen treo ghế | Không match áo đen từ áo trên ghế. |
| Lưng để trần, không thấy quần | Không match đồ đen do áo đen bịa; quần chưa thấy là unknown. |
| Áo trắng + quần đen nhìn rõ | Match đồ đen với bằng chứng quần, không match áo đen. |
| Review bác bỏ fact áo đen | Latest effective facts không dùng fact đó; snapshot cũ vẫn giữ dữ liệu cũ. |
| Hai người/vật nằm trong crop | Không chuyển đồ vật/trang phục giữa mục tiêu và vùng khác. |
| Track hiện liên tục, caption chỉ mỗi 6 giây | Bbox có thể phát liên tục theo metadata detector, không chớp theo caption. |
| Video vượt mốc evidence ±12 giây | Box vẫn có trong các khoảng của đúng track đã quan sát. |
| Mất detection/occlusion dài hoặc đổi track | Không kéo/nội suy qua khoảng không có bằng chứng. |
| Seek, pause, resize, xem toàn phiên | Đúng timestamp/track và bbox khớp người tại mốc video. |
| Mạng lỗi, duplicate batch, tracking đến muộn | Idempotent, watermark/revision đúng; upload backup không hỏng. |

## Kết quả triển khai và kiểm thử · 11/12/2026

- Live query chọn ứng viên trước, sau đó xác minh garment facts bằng scene đánh dấu bbox + crop cùng mốc. Kết quả match/unknown được cache trong process theo hash ảnh, fact, model và prompt; budget tối đa 12 lần gọi model/mỗi nhánh/tra cứu. Facts chưa xác minh, bị từ chối hoặc vượt budget không được tính match; trạng thái partial/unknown được giữ. Qwen vẫn có thể sai và cần kiểm tra ảnh gốc, đây không phải ground truth. Upload giữ đường tra cứu cũ để tiếp tục dùng như backup.
- Review thủ công có version giữ caption gốc, loại fact sai theo exact relation/description ở snapshot mới; snapshot cũ không bị sửa. Prompt và guard hạ xuống unknown khi model tự mô tả áo treo/không rõ, hoặc crop quá hẹp sát mép frame. Không dùng shirtless để suy quần không đen.
- Live bbox được gửi batch nén độc lập caption; batch có thứ tự, checksum, retry idempotent, revision và watermark riêng; không bịa bbox qua khoảng mất detection. Search pin generation/anchor/version; UI dùng version đó, có thông báo khi snapshot chưa có bbox. Upload trả toàn bộ mẫu thuộc track và giữ ranh giới gap; gallery không dùng frame chồng lấn làm bằng chứng rõ ràng.
- Full suite **328 passed in 8,51s**, cùng `node --check` và `git diff --check`. Test bao gồm upload, model verifier budget/cache, unknown, multifact, backfill tail, revision/frozen snapshot, retry và overlap. Phiên bản source cuối đã được áp dụng lên app/backend.
- Backfill dùng YOLO weights đã có trên Mac, FFmpeg lấy mẫu theo thời gian 5 Hz; TRO-1 metadata FPS 1000 không được dùng để suy timestamp. Backfill mới lưu tách biệt trên VPS, không ghi đè segment/caption/track gốc. TRO-2 revision 106: **19/19** evidence được nối; thẻ shirtless có 530 bbox từ 0 đến 105.800 ms, max gap 200 ms. Chrome kiểm tra bbox hiện ở 5/30/60/100 giây, không page error.
- TRO-1 revision 72: **2/36** evidence có anchor duy nhất không chồng người; **34/36 chưa nối** (31 bbox chồng lấp, 3 không tìm thấy anchor theo điều kiện). Video vẫn xem được, nhưng phần lớn thẻ TRO-1 chưa có bbox dày; không tự gán bbox nếu chưa đủ căn cứ. Cần thêm cách xác minh target qua vùng chồng lấp, đánh giá ID switch và chạy thử lại trước khi khẳng định đã sửa hết TRO-1.
- Query thật `tìm người mặc đồ đen` trên hai phiên sau sửa: chỉ trả TRO-1 tại 28.062 ms, áo trắng và quần đen. Không trả các mốc 20.661, 45.863, 47.664 hoặc 59.865 ms đã được xem là sai; kết quả tổng thể còn `unknown=true` do giới hạn xác minh. Lượt đầu 52,37 giây; query lặp 27,17 giây trên môi trường này. Cache không bảo đảm mọi lần lặp đều tức thời vì các candidate khác có thể được xác minh tiếp.
- Upload thực: thư viện có 10 clip ready, chọn một clip và query `người mặc áo đen` trả 2 kết quả; evidence trả 47 samples/1 interval. Đây là smoke test tra cứu và bằng chứng, không phải nạp lại toàn bộ video.
- So sánh readonly với backup `~/footage-live/runtime/backups/before-garment-tracking-v2-20261211.sqlite3`: 2 sessions, 58 observations, 89 segments không đổi; đã tính lại và khớp checksum toàn bộ 89 segment. Có 178 tracking batches và 21 anchors mới. Backup sau backfill: `before-garment-edge-v3-20261211.sqlite3`. App/backend/tunnel/Ollama/VM vẫn chạy; một lần restart gặp TIME_WAIT và SSH gián đoạn, đã khôi phục.

Chưa kiểm chứng lớp 60 người, độ bền live dài hạn hoặc bbox liên tục cho 34 mốc TRO-1 chưa nối. Ảnh thật/log đầy đủ giữ ngoài Git; các bản ảnh tạm phục vụ audit đã được dọn.
