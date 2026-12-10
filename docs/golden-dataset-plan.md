# Kế hoạch golden dataset cho tra cứu ngoại hình

Trạng thái: **đề xuất để thống nhất và thực hiện**, chưa phải bộ dữ liệu hoặc kết quả benchmark. Mục tiêu là so sánh BM25, dense và hybrid trên cùng thông tin đầu vào, đồng thời biết thất bại phát sinh ở detection/tracking, caption, hiểu query, shortlist hay xác minh. Không xem kết quả nhỏ trong [benchmark 005](benchmark-retrieval-005.md) là cơ sở chọn phương pháp cuối cùng.

## 1. Phạm vi và quy mô đề xuất

- **Đơn vị yêu cầu:** câu tiếng Việt, phạm vi video/camera, các thuộc tính cần thỏa tại cùng một người và cùng một thời điểm. Không yêu cầu nối danh tính qua camera.
- **Đơn vị nhãn gốc:** người cụ thể trong một video tại khoảng thời gian hoặc mốc, kèm bounding box/khung tham chiếu. Mỗi thuộc tính có trạng thái và bằng chứng. Không dùng track ID hay `evidence_id` của app làm danh tính chuẩn lâu dài: khi xử lý lại, các ID này có thể thay đổi.
- **Pilot khả thi:** 4–6 video ngắn và 30–50 query, từ ít nhất 2 nguồn/cảnh khác nhau; ước lượng để thiết kế quy trình, không bảo đảm đủ sức phát hiện chênh lệch nhỏ. Với video đông người, bắt đầu từ các cửa sổ ngắn thay vì gán nhãn toàn bộ.
- **Bộ so sánh chính dự kiến:** 12–20 video hoặc đoạn độc lập, 100–200 query tiếng Việt, gồm nhiều người, nhiều mức ánh sáng và mật độ. Các con số là mục tiêu lập kế hoạch, không phải kích thước mẫu được chứng minh đủ về thống kê. Điều chỉnh sau pilot theo thời gian gán nhãn, mức đa dạng và khoảng tin cậy.
- Số nhãn hay số cách đặt câu không thay thế số tình huống đa dạng. Đợt duyệt v3 có 101 nhãn nhưng chỉ 19 frame và 28 nhóm cùng video–mốc–bbox; các nhóm khác mốc vẫn có thể là cùng người. Ghi riêng độ phủ người, mốc, sequence và nhóm paraphrase trước khi kết luận hoặc đề xuất mở rộng. Bản audit và danh sách nhóm nằm trong `data/golden-review-20261205/` ngoài Git.
- Ưu tiên clip có quyền sử dụng và nguồn rõ; tận dụng MOT17/MEVA để phát triển quy trình, kiểm tra giấy phép và giới hạn phân phối từng nguồn. Video do người dùng cung cấp chỉ dùng trong phạm vi được phép. Video, crop, dữ liệu cá nhân và output lớn giữ ngoài Git.
- Giữ video hoặc camera/sequence mới chưa dùng để điều chỉnh hệ thống làm test. Các clip và query đã dùng trong benchmark 003–005, kể cả M002/M004/M008, đưa vào development/regression, không gọi là test độc lập. Chia theo sequence/camera và nguồn khi khả thi; các đoạn trùng hoặc chồng thời gian từ cùng nguồn phải cùng split. Nếu không đủ nguồn thì công bố mức phụ thuộc còn lại.

## 2. Phân bố query cần phủ

Tỷ lệ dưới đây là hướng dẫn khi lấy mẫu, không làm thay đổi độ phổ biến thực tế nếu muốn ước lượng hiệu năng vận hành. Ghi riêng phân bố theo thực tế và tập ca khó.

| Nhóm | Ví dụ | Vai trò |
| --- | --- | --- |
| 1 thuộc tính | “người mặc quần đen”, “người mặc đồ trắng” | Kiểm tra baseline và khái niệm tổng quát |
| 2–3 thuộc tính | “áo trắng, quần đen, mang ba lô” | Các điều kiện phải cùng người, cùng mốc |
| Diễn đạt tương đương | “quần short hồng”, “quần ngắn màu hồng” | Kiểm tra parser và khác biệt từ vựng |
| Quan hệ, chi tiết | “đeo ba lô đen”, “mũ đen có logo trắng” | Tránh gán màu hoặc vật nhầm vị trí/người |
| Mơ hồ hoặc bị che | “quần đen” khi chỉ thấy màu tối | Phân biệt thiếu bằng chứng với sai |
| Ca âm và gần đúng | áo trắng người A, quần đen người B; vật trên bàn | Phát hiện ghép thuộc tính và nền |
| Phạm vi | camera, thời gian, nhiều clip; giờ ghi thiếu | Kiểm tra scope và coverage |
| Không có kết quả | đặc điểm chắc chắn không xuất hiện trong phạm vi đã xem hết | Chỉ đánh dấu âm toàn phạm vi khi phạm vi được khảo sát đầy đủ |

Dự kiến chia query khoảng 30% một điều kiện, 40% nhiều điều kiện, 20% ca khó/gần đúng, 10% phạm vi hoặc âm; các nhãn nhóm có thể chồng nhau nên ấn định quy tắc nhóm chính trước khi đo. Soạn query từ nhu cầu tự nhiên, không nhìn caption và không viết theo kết quả của một phương pháp. Giữ nhóm paraphrase cùng một split, công bố quy tắc tính điểm theo câu và theo nhóm ý định để tránh một ý định nhiều biến thể chi phối trung bình.

## 3. Quy trình gán nhãn

1. Lập danh mục nguồn: `video_id` ổn định, sequence/camera, nguồn, quyền dùng, thời lượng, checksum, split và khoảng thời gian được xem. Thiết lập scope trước khi xem kết quả các phương pháp.
2. Xem video gốc và crop ở mốc liên quan; ghi người, thời điểm, vùng người và thuộc tính theo ảnh. Người gán nhãn không xem caption, điểm tìm kiếm hay tên phương pháp. Nếu clip chuyển mã khác nguồn, ghi cách quy đổi thời gian. Dùng mốc được nhìn thấy; không suy diễn một thuộc tính duy trì liên tục trong khoảng chưa xem.
3. Mỗi điều kiện tại từng người/mốc nhận `match` (ảnh chứng minh), `mismatch` (có bằng chứng trái với điều kiện trên cùng đối tượng), hoặc `unknown` (che khuất, ảnh mờ, màu/loại không phân biệt được). Ghi chú bằng chứng và độ rõ. `unknown` không phải `mismatch`.
4. Với câu nhiều điều kiện, chỉ đánh dấu khớp đầy đủ nếu tất cả `match` tại cùng người và cùng mốc. Lưu từng điều kiện riêng để đánh giá khớp một phần. “dark” không đủ chứng minh “black”; mũ đen logo trắng không phải mũ trắng.
5. Ghi các query không tìm thấy đối tượng chỉ sau khi xem hết phạm vi theo giao thức định trước. Nếu chỉ xem một số mốc, ghi phạm vi khảo sát chưa đầy đủ và không kết luận toàn video âm.
6. Khi không thể xét hết mọi kết quả, tạo pool gồm top-k của **tất cả** phương pháp, cả điểm lấy mẫu độc lập/ngẫu nhiên và ca gần đúng được chọn từ video; ẩn tên phương pháp và vị trí xếp hạng khi chấm. Ghi nhãn `unjudged` cho kết quả chưa được xem, khác với nhãn `unknown` của một ảnh đã xem nhưng không đủ bằng chứng. Pooling có thể bỏ sót và thiên lệch; báo tỷ lệ chưa chấm và phân tích độ nhạy, không coi mọi kết quả ngoài pool là âm. [NIST: incomplete judgments](https://www.nist.gov/publications/retrieval-evaluation-incomplete-information) · [NIST: limits of pooling](https://www.nist.gov/publications/bias-and-limits-pooling-large-collections).
7. Hai người gán độc lập tối thiểu 20% mẫu, chọn theo strata gồm ca dễ, ca khó và âm. Ghi bất đồng theo thuộc tính, đối chiếu rồi phân xử và lưu phiên bản trước/sau. Nếu chỉ có một người, gán lại một mẫu sau thời gian cách quãng và nói rõ chưa đo được đồng thuận giữa người. Model có thể hỗ trợ đề xuất, không làm nguồn gold duy nhất.
8. Kiểm tra chất lượng: xem lại toàn bộ ca âm toàn phạm vi, các nhãn mơ hồ và một mẫu ngẫu nhiên mỗi nhóm; kiểm tra tính hợp lệ của mốc/bbox, split và checksum. Chốt phiên bản test trước khi chạy so sánh.

## 4. Cấu trúc dữ liệu đề xuất

Tách ba loại dữ liệu, có schema/version và validator:

- `videos.jsonl`: `video_id`, nguồn, sequence/camera, checksum, giấy phép/quyền dùng, duration, split và thông tin thời gian.
- `queries.jsonl`: `query_id`, câu tiếng Việt nguyên văn, scope, nhóm ý định/paraphrase, điều kiện chuẩn do người gán và nhóm ca. Điều kiện tiếng Anh tham chiếu là tùy chọn để phân tích có kiểm soát, không thay thế đánh giá prompt thật.
- `judgments.jsonl`: `query_id`, `video_id`, `person_ref` nội bộ từng video, `offset_ms` hoặc khoảng đã đối chiếu, bbox, trạng thái từng điều kiện, nhãn tổng hợp, nguồn/bằng chứng, người gán và phiên bản. Lưu riêng trạng thái `unjudged` ở cấp cặp query–kết quả, không đặt vào nhãn thuộc tính.

Ví dụ rút gọn, số và ID chỉ minh họa:

```json
{"query_id":"q001","video_id":"v001","person_ref":"p02","offset_ms":4200,"bbox_xyxy":[110,45,185,310],"conditions":[{"name":"áo trắng","status":"match"},{"name":"quần đen","status":"unknown","note":"quần màu tối; không phân biệt được đen"}],"overall_status":"unknown","annotation_version":"v1"}
```

Ở đây `overall_status: unknown` nghĩa là chưa đủ cơ sở kết luận khớp đủ hay không khớp; không biến điều kiện `unknown` thành nhãn phủ định.

Tạo bảng ánh xạ **theo từng run** từ nhãn video/người/mốc sang `run_id`, `track_id`, `evidence_id` bằng thời gian và bbox/IoU, có kiểm tra thủ công mẫu và ghi các trường hợp không ánh xạ được. Nếu một người bị tách thành nhiều track, ghi nhận các track tương ứng mà không gộp cross-camera. Đánh giá mốc có sai số thời gian cho phép được định nghĩa trước, ví dụ ±1 giây chỉ khi cùng người và ảnh tại chính mốc vẫn chứng minh đủ thuộc tính; với các thuộc tính thay đổi, không dùng dung sai để suy ra đồng thời. Một ảnh tham chiếu không đại diện cho toàn bộ các mốc khác của track.

## 5. Thiết kế so sánh công bằng

Cố định cùng snapshot video, output detector/tracker, caption/facts, scope, query và ngưỡng tài nguyên cho BM25 chunk, dense chunk và hybrid chunk. Thử dense/hybrid với điều kiện tiếng Anh và tiếng Việt; ghi rõ BM25 nhận điều kiện tiếng Anh. Không đồng thời thay prompt caption hoặc bộ xác minh rồi quy khác biệt cho retrieval. Giữ phiên bản code/model, config, checksum và seed.

- **Tầng A — độ bao phủ thị giác:** mốc/người có trong video có được detect, track và lấy mẫu không? Tỷ lệ gold có quan sát hợp lệ; báo track bị chia và không có crop. Đây là tầng thượng nguồn, không quy cho retrieval.
- **Tầng B — caption và hiểu query:** ảnh có thuộc tính nhưng caption/facts ghi đúng, thiếu hay sai? Query có dịch đúng vật, màu, quan hệ và từ bổ nghĩa không? Đánh giá query thật bằng model; thêm phép kiểm soát dùng cùng điều kiện chuẩn để cô lập retrieval.
- **Tầng C — shortlist:** cùng caption và điều kiện đã cố định, đo recall trên các mốc có gold đã ánh xạ được ở shortlist @10, @30, @50; tách mốc không có caption hỗ trợ. Cần đo cả candidate ranking và tỷ lệ gold không được đưa vào index. Nhãn chưa đầy đủ chỉ cho recall trên phần tham chiếu đã biết, không suy ra recall toàn video.
- **Tầng D — kết quả cuối:** cùng verifier và ngân sách, đo tỷ lệ query có ít nhất một kết quả đúng @5, precision trên các thẻ đã được xét, tỷ lệ thẻ 100% sai, trạng thái unknown và bằng chứng cùng mốc. Công bố số thẻ chưa chấm và tỷ lệ đã chấm; không gọi judged precision là precision toàn bộ. Với query âm chỉ đo false positive nếu phạm vi âm đã được xác nhận đủ.
- **Tài nguyên:** thời gian end-to-end, thời gian từng tầng, số lượt gọi Qwen, thời gian nạp/index và tài nguyên bộ nhớ. Đo các cấu hình theo thứ tự ngẫu nhiên, ghi tải đồng thời, cold/warm; lặp lại các lượt và tách chi phí nạp model. VPS của chủ dự án dùng theo [setup](setup.md#qwen-trên-vps-của-chủ-dự-án); không tải footage riêng tư lên VPS nếu chưa có quyền hoặc kiến trúc gửi ảnh không đáp ứng phạm vi cho phép.
- Báo kết quả theo query, video, nhóm ca và toàn bộ tập; so chênh lệch theo cặp cùng query. Dùng bootstrap theo nhóm video/sequence cho khoảng tin cậy nếu số nhóm đủ; nếu ít nhóm, trình bày từng nhóm và xem ước lượng là thăm dò. Không coi các query hoặc mốc cùng video là độc lập hoàn toàn.

## 6. Lộ trình và sản phẩm

| Giai đoạn | Việc làm | Đầu ra / điều kiện chuyển bước |
| --- | --- | --- |
| 0 · Chốt phạm vi | Chọn nguồn, quyền, ngân sách, số người gán và mục tiêu | Danh sách nguồn/split dự kiến và quy tắc dùng dữ liệu |
| 1 · Pilot | Chọn 4–6 video, 30–50 query, làm schema và gán nhãn thử | Mẫu dữ liệu, hướng dẫn gán, thời gian thực tế/query, danh sách bất đồng |
| 2 · Hoàn thiện | Sửa hướng dẫn theo pilot; gán nhãn độc lập và kiểm tra chất lượng | Dataset version, nhật ký phân xử, validation report |
| 3 · Đánh giá | Đóng băng test; chạy retrieval kiểm soát và pipeline thật | Manifest, snapshot/fingerprint, kết quả từng ca, lỗi từng tầng, báo cáo |
| 4 · Quyết định | Chốt trước ngưỡng chất lượng, độ trễ và tài nguyên phù hợp | Chọn cấu hình hoặc kết luận chưa đủ bằng chứng; không chọn bằng kết quả test lặp lại để tối ưu |

**Ước lượng nguồn lực:** chưa có số giờ đáng tin cậy. Pilot phải bấm giờ tách biệt thời gian xem video, gán nhãn, phân xử và chạy model, sau đó nhân với khối lượng thực tế. Người dùng có thể trực tiếp đánh dấu, hoặc cung cấp video/quyền dùng và duyệt các nhãn do người hỗ trợ đề xuất.

**Việc đầu tiên sau khi thống nhất:** chọn 4–6 clip cho pilot, đánh dấu 10 query đại diện và 20–30 mốc ứng viên để hiệu chỉnh schema/giao thức; số mốc này không đại diện toàn bộ video và không dùng để kết luận phương pháp tốt nhất.
