# Kế hoạch benchmark các phương pháp trên golden v4

Trạng thái: **kế hoạch; chưa nạp video, chưa gọi model và chưa chạy benchmark**. Mục tiêu là chọn phương pháp có kết quả tra cứu đáng tin cậy nhất trong điều kiện sử dụng của dự án, đồng thời công bố khi mẫu chưa đủ để phân định. Nguồn chuẩn: `data/golden-review-20261205/reviews/golden-review-v4-da-duyet.json`, giữ nguyên bản gốc; ghi SHA-256, phiên bản, thời gian và bản sao chỉ đọc trong mỗi đợt chạy.

## Bộ dữ liệu hiện có và giới hạn

Bản đã duyệt có 9 video, 76 câu tiếng Việt và 121 nhãn hình ảnh `human_reviewed`: 75 `match`, 37 `mismatch`, 9 `unknown`. Có 30 frame và 48 nhóm cùng video–mốc–bbox; các nhóm khác mốc vẫn có thể là cùng một người. Trong 76 câu có 57 câu có ít nhất một nhãn, 46 câu có ít nhất một `match`; 19 câu chưa có nhãn. Các con số là số bản ghi tham chiếu, không phải số người độc lập hay toàn bộ người phù hợp trong các video.

Các câu về vị trí, hành động, quan hệ giữa người, phạm vi không rõ hoặc chuỗi sự kiện được giữ trong bộ nhưng đánh giá riêng khả năng từ chối/giải thích hoặc làm rõ. Phân loại `expected_handling` hiện là đề xuất, chưa được xác nhận riêng trong tệp review, không tự coi là gold đã duyệt. Các câu thuộc diện này không tự đưa vào mẫu số tính chất lượng retrieval ngoại hình. Không biến câu chưa có nhãn thành âm toàn video.

## 1. Kiểm tra và đóng băng dữ liệu

1. Xác thực JSON, ID, checksum video, mốc trong thời lượng, bbox, trạng thái từng điều kiện, trạng thái tổng hợp và những nhãn đã duyệt. Phát hiện các thay đổi của người dùng so với bản đề xuất nhưng không ghi đè hay suy diễn lại ghi chú. Lưu `unknown` đúng như người duyệt chọn.
2. Kiểm tra cách đếm: nhóm theo câu hỏi/ý định, video–mốc–bbox và sequence; không xem 121 bản ghi là 121 người độc lập. Không tự nối cùng người ở nhiều mốc hoặc camera. Lưu bảng thống kê trước khi chạy.
3. Chốt scope cho từng phép đo: phạm vi một clip/camera hay nhiều clip và thời gian nào, căn theo ý định câu hỏi và metadata thực có. Không đặt tên camera hay thời gian giả vào câu. Không suy ra thời gian ghi thực từ offset video. Với câu mơ hồ, lưu là ca cần làm rõ; không đo là âm.
4. Vì bộ nhỏ và đã được xem trong quá trình phát triển, xem phép đo chính là **pilot thăm dò**, không gọi toàn bộ tập là test mù độc lập. Nếu chia theo video/sequence để thử tổng quát hóa, giữ video/sequence và nhóm paraphrase liên quan cùng split; công bố split cố định và số lượng từng nhóm. Không điều chỉnh dựa trên phần dự kiến báo cáo cuối rồi gọi phần đó độc lập. Nếu số lượng quá ít để chia có ý nghĩa, báo kết quả theo từng video và nêu giới hạn.

## 2. Tạo kho benchmark và ánh xạ nhãn

Việc nạp và chạy model chỉ diễn ra **khi bắt đầu phép thử**, sau giai đoạn gán nhãn đã duyệt; không thay đổi kho app của người dùng. Tạo kho benchmark riêng, ghi source clip checksum và config; Qwen trên VPS qua tunnel trong [setup](setup.md#qwen-trên-vps-của-chủ-dự-án), app/worker, YOLO và E5 trên Mac. Ghi model digest, code revision/diff, prompt caption, khoảng lấy mẫu, detector/tracker, version ffmpeg và snapshot SQLite. Chỉ chạy một lần nạp cho mọi phương pháp; không tạo caption khác nhau theo phương pháp.

1. Chạy detector/tracker/caption qua pipeline hiện hành vào kho riêng. Giữ mốc, bbox gốc, frame tham chiếu và đường chuyển đổi tọa độ/thời gian giữa clip và video sau chuẩn hóa. Khóa snapshot để các phương pháp dùng cùng quan sát, facts và index-version.
2. Tạo bảng ánh xạ từ `judgment_id` và `video_id`, `offset_ms`, `bbox_xyxy` sang `(run_id, track_id, evidence_id)`, theo từng lần xử lý. Quy định trước tiêu chí candidate: cùng video, tại mốc lấy mẫu của chính ảnh, bbox có IoU ít nhất 0,5 và sai lệch tối đa 1 giây để **đề xuất** ánh xạ; đây là ngưỡng pilot, không tự chứng minh cùng người hoặc cùng thuộc tính. IoU/ngưỡng thấp, chồng lấn, mất crop hoặc lệch thời gian ghi `unmapped`/`ambiguous`. Người kiểm tra đối chiếu ảnh crop và video, đặc biệt với nhiều người, track tách, chuyển động hoặc thay đổi thuộc tính. Chỉ xác nhận nhãn tại mốc được chứng minh, không chuyển nhãn 1 giây sang mốc khác nếu chưa xem lại ảnh tại chính mốc mới.
3. Không bỏ các nhãn `unmapped` khỏi báo cáo: tách mất từ detection/tracking/lấy mẫu, mất do ánh xạ mơ hồ và mất do retrieval. Shortlist recall trên gold ánh xạ là **có điều kiện**, báo kèm tỷ lệ gold được ánh xạ và recall end-to-end trên các mốc tham chiếu khi cách đối chiếu đã đủ tin cậy. Track ID chỉ có nghĩa trong cùng run và clip.
4. Chuyển mapping được kiểm tra sang manifest của runner. Runner hiện dùng `expected_evidence_ids`, `forbidden_full_match_ids`, `judged_evidence_ids`; golden v4 hiện chưa phải manifest tương thích. Viết adapter/validator và kiểm thử với fixture trước khi dùng. Nhãn `match` chỉ có thể vào tập expected khi có ánh xạ đúng; `mismatch` vào forbidden phù hợp với cùng query/mốc; `unknown` giữ riêng, không coi là dương hay âm. Nếu không có ánh xạ, không đưa thành `mismatch` và không giấu khỏi mẫu số thượng nguồn.
5. Kiểm tra runner hiện tại dùng đúng ID bằng chứng; cần bổ sung matching theo người/mốc đã được phê duyệt nếu thẻ trả về một mốc khác cùng người. Không tự công nhận mốc khác chỉ vì trùng track hoặc gần giờ. Tổ chức manual review các thẻ không khớp ID gold nhưng có thể là kết quả hợp lệ.

## 3. Ma trận so sánh

Cùng scope, snapshot, chunk, shortlist, ngân sách xác minh và tài nguyên; lần chạy được trộn thứ tự theo seed, giữ danh sách lỗi. Mặc định pilot lấy shortlist 50, tối đa 12 quan sát cần Qwen; phân tích độ nhạy shortlist 10/30/50 nếu tài nguyên cho phép. Các con số này là cấu hình thử, không phải ngưỡng chất lượng.

| Phương pháp | Query đầu vào retrieval | Vai trò |
| --- | --- | --- |
| BM25 chunk | Điều kiện tiếng Anh do Qwen sinh | Baseline đang dùng |
| Dense chunk | Điều kiện tiếng Anh | So semantic trên cùng biểu diễn tiếng Anh |
| Dense chunk | Điều kiện tiếng Việt | Kiểm tra cross-lingual trên caption tiếng Anh |
| Hybrid chunk | BM25 tiếng Anh + dense tiếng Anh | Kết hợp từ khóa/ngữ nghĩa |
| Hybrid chunk | BM25 tiếng Anh + dense tiếng Việt | Kiểm tra nhánh semantic tiếng Việt |
| Exhaustive | Qwen xét mọi caption | Đối chứng bổ sung, chi phí cao; verifier khác nên không quy chênh lệch riêng cho shortlist |

Chạy **hai chế độ**: (A) retrieval có kiểm soát dùng cùng điều kiện Việt–Anh do người xác nhận; trong v4 chưa có tất cả bản dịch tiếng Anh gold, cần tạo và duyệt trước chế độ này; và (B) end-to-end dùng nguyên prompt tiếng Việt để Qwen tự phân tích. Chỉ so phương pháp khi query, scope, bằng chứng và ngân sách giống nhau. Ghi điều kiện Qwen thực sinh, kể cả mất nghĩa. Nhãn query `expected_handling` chưa duyệt phải được phân xử hoặc báo riêng, không bí mật loại các câu hệ thống trả lỗi.

## 4. Chỉ số và kiểm tra chất lượng

- **Đầu vào → quan sát:** số và tỷ lệ mốc gold có detection/crop/ánh xạ hợp lệ, lỗi theo video; mô tả lý do mốc chưa ánh xạ.
- **Nhận và dịch query:** tỷ lệ giữ đúng vật, màu, quan hệ và từ bổ nghĩa; ghi các lần parser lỗi hoặc trả lời không hỗ trợ. Báo theo nhóm ý định, không chỉ theo câu biến thể.
- **Shortlist:** recall trên mốc dương đã ánh xạ @10/@30/@50 và số lượng dương đã biết bị mất, theo từng video/query. Nhãn dương chưa đầy đủ nên kết quả là **recall trên các nhãn đã biết**, không phải recall toàn bộ người có trong video.
- **Kết quả cuối:** tỷ lệ câu có ít nhất một thẻ khớp đủ đúng @5 trong những câu có dương tham chiếu; precision trên thẻ đã được xem (ghi rõ mẫu số), số thẻ khớp đủ bị xác nhận sai, kết quả `unknown` và thẻ chưa gán nhãn. Không tính các ca `unknown` hoặc `unjudged` thành đúng/sai. Tách trường hợp query không có dương đã biết với trường hợp scope đã được xem đầy đủ và xác nhận âm.
- **Kiểm tra công thức runner:** `judged_precision_at_k` hiện đếm thẻ có ID trong `expected_evidence_ids` dù thẻ chỉ khớp một phần; không dùng chỉ số này làm precision của thẻ khớp đủ. Cần bổ sung phép tính riêng cho thẻ được hệ thống công bố khớp đủ, dựa trên nhãn ảnh đã được chấm và giữ `unknown`/`unjudged` ngoài mẫu số có thể kết luận. Kiểm thử công thức bằng ca thẻ khớp một phần, ca âm, chưa rõ và chưa được chấm.
- **Chấm bổ sung theo pool:** gom top 5/10 của mọi phương pháp và mẫu độc lập, ẩn tên phương pháp; cho người duyệt nhãn các thẻ còn `unjudged` trước khi kết luận precision/false positive. Giữ lại nhãn `unknown` nếu ảnh không rõ. Báo tỷ lệ đã chấm và quy trình chọn pool. Nhãn đã duyệt theo quy ước của người dùng như “coi là đen” được giữ nguyên; ghi rõ quy ước này trong báo cáo, không thay bằng quyết định tự động.
- **Độ trễ/tài nguyên:** thời gian từng bước và end-to-end, số lượt Qwen, thời gian nạp/index, CPU/RAM, số lần lỗi. Lặp lại ít nhất 2 lượt khi khả thi, seed và thứ tự ngẫu nhiên, ghi cold/warm và tải VPS đồng thời; không so thời gian các lượt có tải khác nhau như đo công bằng.
- **So sánh:** cùng query/video theo cặp và theo `intent_group`; báo từng video, tỷ lệ mẫu đã chấm và phân bố nhóm. Chỉ dùng bootstrap theo video/sequence và khoảng tin cậy khi số nhóm đủ; với 9 video/ít nguồn và nhãn lặp, trình bày chênh lệch và từng video như thăm dò, không hứa có ý nghĩa thống kê.

## 5. Nguyên tắc kết luận và kết quả bàn giao

Chốt tiêu chí lựa chọn trước khi chạy: ưu tiên **số kết quả đầy đủ đúng đã được kiểm chứng và độ chính xác trên pool được chấm**, cùng bảo đảm không tăng đáng kể kết quả sai hoặc nhãn chưa rõ bị tuyên bố đúng. Không thể chọn chỉ bằng thời gian hay shortlist recall. Công bố top-5 chưa được chấm, chi phí và độ trễ; nếu cách đo chưa đủ công bằng hoặc chênh lệch không ổn định giữa video, kết luận **chưa đủ dữ liệu** và ghi chính xác cần bổ sung video/nhóm nào. Không tự xem các ngưỡng pilot là yêu cầu sản phẩm.

Đầu ra: fingerprint golden và snapshot, manifest + bảng ánh xạ/kết quả chưa ánh xạ, rows từng lượt và trace, bảng tổng hợp theo từng phương pháp/video, danh sách thẻ cần người duyệt và báo cáo tiếng Việt nêu lựa chọn kèm giới hạn. Video, crop, traces và nhãn cá nhân giữ ngoài Git; báo cáo không chứa bí mật.
