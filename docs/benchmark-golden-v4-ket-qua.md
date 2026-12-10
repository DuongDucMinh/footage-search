# Benchmark golden v4 · kết quả pilot

Ngày 07-12-2026. **Chưa đủ bằng chứng để khẳng định một phương pháp chính xác nhất.** Trong mẫu này, hybrid chunk dùng dense tiếng Việt có precision cao nhất ở cả hai phép thử; BM25 chunk có nhiều lượt có ít nhất một thẻ đúng hơn trong hai phép đó. Exhaustive tìm được thẻ đúng ở nhiều lượt hơn nhưng cũng đưa ra nhiều thẻ sai hơn. Các chênh lệch cần được đọc cùng giới hạn nhãn và phép đo dưới đây.

## Phạm vi và cách tính

Nạp một lần 9 video công khai vào kho benchmark riêng, tạo 764 quan sát. So năm cấu hình trên cùng snapshot, 85 cặp câu–clip, shortlist 50, tối đa 12 quan sát xác minh, top 5 và hai lượt xáo trộn. Exhaustive xét toàn bộ caption và dùng verifier khác. Controlled dùng cùng điều kiện Việt–Anh cho từng ca; người dùng đồng ý dùng toàn bộ điều kiện, nhưng bản dịch do trợ lý chuẩn bị và chỉnh chưa được duyệt độc lập từng câu, nên đây là **controlled thăm dò**.

Người dùng duyệt 431 cặp câu–ảnh xuất hiện dưới dạng thẻ khớp đủ ở top 5 của ít nhất một cấu hình trong ba đợt. Một cặp có golden `unknown` nhưng pool `match`: giữ là chưa thể kết luận trong bản chấm điểm, không sửa hai tệp gốc. Các thẻ `unknown` và `unjudged` không vào mẫu số precision. Thẻ khớp một phần chưa được chấm đầy đủ.

Hai lượt `q34` trên MOT17-05 của hybrid Việt lỗi Qwen ở cả end-to-end lẫn controlled. Để so sánh theo cặp, loại hai lượt này khỏi **mọi cấu hình**, kể cả exhaustive; mỗi cấu hình còn 168 lượt trên 84 cặp câu–clip. Các lượt lặp và câu biến thể không phải mẫu độc lập.

## Kết quả end-to-end

`Đúng`, `sai` và `không rõ` đếm các thẻ top 5 được hệ thống tuyên bố khớp đủ trên 168 lượt. Precision = đúng / (đúng + sai). Cột cuối đếm lượt có ít nhất một thẻ được duyệt đúng; đây không phải recall toàn bộ người trong video.

| Cấu hình | Đúng | Sai | Không rõ | Precision trên thẻ rõ | Lượt có thẻ đúng |
| --- | ---: | ---: | ---: | ---: | ---: |
| BM25 chunk | 238 | 54 | 40 | 81,5% | 84/168 |
| Dense chunk · Anh | 232 | 60 | 32 | 79,5% | 80/168 |
| Dense chunk · Việt | 196 | 50 | 32 | 79,7% | 66/168 |
| Hybrid chunk · Anh | 239 | 57 | 32 | 80,7% | 80/168 |
| Hybrid chunk · Việt | 234 | 48 | 38 | 83,0% | 82/168 |
| Exhaustive | 262 | 162 | 98 | 61,8% | 109/168 |

Mọi thẻ được tuyên bố khớp đủ trong top 5 của phạm vi này đã có nhãn pool; một xung đột được giữ trong `không rõ`. Các con số đếm theo lượt, do đó một câu–ảnh có thể xuất hiện hai lần. Nếu gộp trùng hai lượt theo câu–ảnh trong từng cấu hình, precision lần lượt là **81,0%, 78,9%, 79,7%, 80,5%, 83,0% và 61,1%** theo thứ tự bảng; các câu biến thể và mốc cùng người vẫn không độc lập.

Chênh lệch giữa BM25 và hybrid Việt thay đổi theo clip: ở MEVA-G509, BM25 có 62 thẻ đúng / 10 sai, hybrid Việt 60 / 14; ở MOT17-05, BM25 92 / 24, hybrid Việt 94 / 14. Exhaustive có thêm lượt tìm được thẻ đúng nhưng tăng thẻ sai, và verifier khác nên không thể quy chênh lệch riêng cho shortlist. Nếu cần chọn một baseline thực dụng để tiếp tục phát triển, **BM25 chunk** là lựa chọn có căn cứ; hybrid Việt đáng tiếp tục kiểm tra khi ưu tiên precision, chưa chứng minh tốt hơn ổn định.

## Controlled thăm dò

Trên cùng 168 lượt ghép cặp, precision trên thẻ có nhãn rõ và số lượt có ít nhất một thẻ đúng lần lượt là: BM25 **81,4%, 92/168**; dense Anh **78,6%, 88/168**; dense Việt **79,1%, 76/168**; hybrid Anh **80,5%, 88/168**; hybrid Việt **81,9%, 90/168**. Không gộp các số này với end-to-end: điều kiện đầu vào khác và bản dịch chưa được duyệt riêng. Hai ca có cách xử lý phạm vi/câu hỏi còn là đề xuất, không tự coi là gold.

## Giới hạn và phân tích lỗi

- Golden có 121 bản ghi nhưng chỉ 48 nhóm video–mốc–bbox; 19 bản ghi được xác nhận ánh xạ đúng mốc, tương ứng 6 ID bằng chứng và 12 bản ghi dương. Nhãn lặp và phạm vi video ít; đây không phải test mù hay tập người độc lập. Không suy rộng recall sang toàn video.
- Trên 12 mốc dương đã ánh xạ, tiền tố shortlist 10/30/50 giữ lần lượt 7/11/11 mốc với BM25 và 0/0/3 với dense Việt. Đây là phân tích trace, không phải chạy lại toàn pipeline với shortlist 10/30.
- Các thẻ được duyệt có thể đúng tại một mốc khác mốc golden; không chuyển nhãn chỉ vì trùng track. Một crop chứa hai người gây 13 bản ghi ánh xạ `uncertain` thực chất là cùng một ảnh; caption mô tả người khác với người được khoanh gold.
- Trong pool, một ca tìm áo sáng được verifier đánh khớp dù trích caption áo polo xanh đậm. Parser còn tự thêm áo xanh dương và quần tối vào câu “Tìm người xuất hiện lúc nãy” ở cả 10 lượt thử. Những lỗi này cần xử lý bằng fixture hồi quy trước khi thay đổi ứng dụng và đánh giá lại.
- Mười chín câu chưa có nhãn được thử riêng, không tính là câu âm. Trong 190 lượt, 10 lượt `UnsupportedQuery` thuộc câu về chuỗi hành động; các câu còn lại trả kết quả nhưng chưa có phân xử độc lập cho cách xử lý.
- Trung vị quan sát được của exhaustive là 58,24 giây, so với khoảng 0,31–0,36 giây ở các đường retrieval. Các đợt chạy khác thời điểm, chưa kiểm soát tải/cache, nên không coi đây là so sánh độ trễ công bằng.

Không yêu cầu người dùng duyệt thêm. Các nhãn chưa rõ, xung đột hoặc chưa được chấm được giữ nguyên giới hạn trong báo cáo. Nếu tiếp tục nghiên cứu sau này, cần mẫu độc lập và nhãn đầy đủ hơn; không cần thực hiện để hoàn tất pilot hiện tại.

## Dấu vết và kiểm tra

Golden SHA-256 `b2ec5489d08c3b9c213a0b16c5f94b77ee1fdd8890905f9b853dff78f43da4a3`; snapshot SQLite SHA-256 `f4dbf76d8979eadacc1a3574656ef4d3da0cf9cfa71480eecf9456635b59d09d`. Nhãn gốc, rows, bản sao chấm bảo thủ và bảng xung đột nằm tại `data/benchmarks/golden-v4-20261206/` hoặc thư mục review ngoài Git. [Ghi chú chi tiết](benchmark-golden-v4-tam-thoi.md). Bộ kiểm thử: `90 passed`; `git diff --check` đạt.
