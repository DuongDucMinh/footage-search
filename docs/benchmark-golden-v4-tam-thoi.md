# Golden v4 · ghi chú và các lượt phân tích

Kết quả sau lượt duyệt bổ sung đã được cập nhật tại [báo cáo tổng hợp](benchmark-golden-v4-ket-qua.md). Các đoạn nói về pool cũ và kết quả tạm thời bên dưới giữ lại để giải thích quá trình.

Đợt chạy từ ngày 06-12-2026, giờ Việt Nam. **Chưa đủ bằng chứng để chọn phương pháp chính xác nhất**: mẫu nhỏ, có nhãn lặp và phân loại cách xử lý câu hỏi chưa được xác nhận đầy đủ. Đây là pilot thăm dò, không phải test mù độc lập.

## Dữ liệu và nạp

- Golden SHA-256 `b2ec5489d08c3b9c213a0b16c5f94b77ee1fdd8890905f9b853dff78f43da4a3`; kiểm tra checksum, thời lượng và kích thước của cả 9 video thành công. 121 bản ghi gồm 75 `match`, 37 `mismatch`, 9 `unknown`; tất cả có trạng thái `human_reviewed`.
- 121 bản ghi thuộc 48 nhóm video–mốc–bbox, không phải 121 người độc lập. Các mốc khác có thể cùng một người; không nối danh tính tự động. 19/76 câu chưa có nhãn. Phân loại cách xử lý của 64 câu vẫn là đề xuất.
- Nạp đủ 9 clip vào kho riêng, tạo 764 quan sát và không có lỗi parse caption theo worker. YOLO11n/ByteTrack và E5 chạy trên Mac; Qwen3-VL 2B chạy qua VPS. Model digest `afc393e3572c07db0bc84aa460d928a16c75f3fbb9ca9e0dccc4fbd2dafb573e`. Snapshot SQLite SHA-256 `f4dbf76d8979eadacc1a3574656ef4d3da0cf9cfa71480eecf9456635b59d09d`.
- Với IoU ≥ 0,5 và lệch không quá 1 giây, 55/121 bản ghi có ít nhất một ứng viên; 19 trong số đó có ứng viên đúng mốc, 36 chỉ có ứng viên lệch mốc, 66 không có ứng viên. Đây là số bản ghi, không phải số người và chưa phải ánh xạ được duyệt. Lệch mốc không tự chuyển nhãn. Với MOT17-03, 31/32 bản ghi không có ứng viên theo ngưỡng này. Chưa thể tách chắc chắn lỗi detection, tracking, lấy mẫu và ánh xạ.

## Lượt end-to-end

Chạy 85 cặp câu–clip có ít nhất một bản ghi, với scope clip thử nghiệm; giữ riêng hai ca có phân loại đề xuất cần làm rõ phạm vi hoặc câu hỏi. Dùng cùng snapshot, shortlist 50, tối đa 12 quan sát xác minh, top 5, hai lượt xáo trộn theo seed 20261206. Năm cấu hình là BM25 chunk, dense chunk tiếng Anh/Việt và hybrid chunk tiếng Anh/Việt. Nhãn chưa được đưa vào manifest tạm; 19 câu không nhãn không được coi là âm.

Tổng 850 lượt, 848 thành công. Hai lượt `hybrid/chunk/vi` cùng câu `q34` và clip MOT17-05 báo lỗi model sau khoảng 30 giây ở bước Qwen verification; các lượt khác của ma trận hoàn thành. Không đủ căn cứ xác định nguyên nhân sâu hơn. Hai lượt lỗi được giữ trong log và không tính là kết quả âm. 405 cặp câu–ảnh duy nhất xuất hiện trong top 5 các lượt thành công đã được gom thành pool ẩn tên phương pháp. Các giá trị 0 trong cột lỗi khớp đủ của báo cáo runner ban đầu chỉ phản ánh manifest tạm không có nhãn âm, không chứng minh không có false positive; dùng bảng chấm lại bên dưới.

Lượt controlled với bản dịch được xác nhận riêng từng câu và phân xử `expected_handling` chưa thực hiện. Phân tích độ nhạy shortlist theo tiền tố trace được trình bày bên dưới. Bản dịch do Qwen sinh và thời gian chạy không đủ để chọn phương pháp; tải VPS và cache chưa được kiểm soát như phép đo độ trễ công bằng.

Ngày 07-12, người dùng yêu cầu dùng toàn bộ điều kiện. Đã chuẩn bị 85 cặp câu–clip với điều kiện cố định cho 57 câu, bao gồm cả những câu có `expected_handling` đề xuất cần làm rõ; sẽ báo nhóm đó riêng. Trợ lý chỉnh 10 bản dịch/cách tách rõ ràng có nguy cơ mất nghĩa (ví dụ `váy đỏ` bị dịch thành `red pants`); bản trước và sau nằm trong `controlled-translation-changes.json`. Việc đồng ý dùng toàn bộ không phải xác nhận độc lập từng bản dịch, nên đợt này là **controlled thăm dò**, không gọi cặp điều kiện là gold đã được duyệt riêng. Có 19 câu không có bản phân tích trong các lượt đã chạy và không thuộc 85 cặp này; không coi là âm.

Đối chứng exhaustive đã hoàn thành 170/170 lượt không lỗi, cùng 85 cặp và hai lượt. Thời gian trung vị 58,24 giây và p95 116,54 giây trên các lượt hoàn thành, so với khoảng 0,31–0,36 giây trung vị cho các cấu hình retrieval trước đó; các lượt chạy khác thời điểm, tải/cache không được khống chế nên đây chỉ là quan sát chi phí, không phải so sánh độ trễ công bằng. Exhaustive dùng verifier khác nên không quy khác biệt chỉ cho shortlist. Trên 12 mốc dương được ánh xạ, cả 12 có trong phạm vi xét toàn bộ; số ca có đúng ID gold khớp đủ @5 là 1/12 ở lượt đầu và 0/12 ở lượt hai. Điều này không tính các thẻ đúng tại mốc khác.

Tại thời điểm trước lượt duyệt bổ sung, top 5 exhaustive có 163 cặp câu–ảnh khớp đủ mới chưa nằm trong pool đã duyệt. Người dùng sau đó đã duyệt bổ sung; xem báo cáo tổng hợp để biết kết quả cuối.

Controlled thăm dò đã hoàn thành 850 lượt, trong đó 848 thành công; hai lượt `q34`/MOT17-05/hybrid Việt tiếp tục báo `ModelError` ở bước xác minh. Sau khi loại cặp lỗi ở mọi phương pháp, mỗi cấu hình có 168 lượt. Pool bổ sung gộp exhaustive và controlled có 186 cặp câu–ảnh khớp đủ mới; người dùng đã duyệt sau đó. Bản dịch controlled chưa được duyệt độc lập từng câu, nên kết quả vẫn là thăm dò.

Trên 12 mốc dương gold đã ánh xạ, mỗi lượt controlled cả năm cấu hình đều có 1/12 ca khớp đủ đúng ID @5. Shortlist giữ 11/12 mốc ở BM25, dense Anh và hai hybrid; dense Việt giữ 2/12. Các số này không tính thẻ đúng ở mốc khác và không thay thế precision trên pool được duyệt đầy đủ.

Để thử đủ 76 câu theo yêu cầu, 19 câu chưa có nhãn được chạy riêng trên phạm vi thử nghiệm gồm toàn bộ 9 clip, với năm cấu hình và hai lượt: 190 lượt, gồm 180 lượt trả kết quả và 10 lượt `UnsupportedQuery` của `q40` về chuỗi đi qua rồi quay lại. Kết quả này không có nhãn đúng/sai và `expected_handling` vẫn chỉ là đề xuất. Với `q39` (“Tìm người xuất hiện lúc nãy”), cả 10 lượt parser tự thêm áo xanh dương và quần tối màu dù câu không có mô tả đó; 6 lượt trả ít nhất một thẻ. Với `q63` yêu cầu hai người đi cùng, parser tách áo trắng và áo đen thành hai điều kiện ngoại hình, làm mất quan hệ giữa hai người; cả 10 lượt trả thẻ, nhưng không có thẻ khớp đủ trong top 5. Với `q70` hỏi đi từ trái sang phải, parser chỉ giữ `person` và cả 10 lượt không trả thẻ. Đây là quan sát phân tích câu và đầu ra, không coi việc trả hay không trả thẻ là đúng/sai nếu chưa có phân xử độc lập.

## Sau lượt duyệt ánh xạ

Ngày 07-12, tệp người dùng lưu trong `reviews/` xác nhận 19 bản ghi đúng mốc, đánh dấu 23 bản ghi cùng người nhưng khác mốc và 13 bản ghi chưa chắc. Mười chín bản ghi được xác nhận tương ứng 6 `evidence_id` khác nhau, gồm 12 `match`, 4 `mismatch`, 3 `unknown`. Các bản ghi lệch mốc chưa được chuyển nhãn: cùng người trong khoảng thời gian ngắn không tự xác nhận từng thuộc tính tại mốc mới.

Cả 13 bản ghi chưa chắc đều trỏ tới cùng một crop ở MOT17-05. Đối chiếu crop, ảnh toàn cảnh và ảnh gold cho thấy khung phát hiện chứa cả người áo đỏ được khoanh trong gold và người mặc vest ở tiền cảnh. Caption của hệ thống mô tả người mặc vest; không thể gán nhãn của người áo đỏ cho crop này. Sai lệch thời gian là 667 ms. Giữ các bản ghi ở trạng thái chưa chắc, và bổ sung ảnh toàn cảnh có khung phát hiện trong giao diện duyệt để phát hiện crop lẫn người. Đây là một crop lặp trên 13 bản ghi, không phải 13 sự cố độc lập.

Chấm lại rows theo các ánh xạ đúng mốc đã xác nhận, không thêm nhãn pool. Trong 12 cặp câu–clip có nhãn dương được ánh xạ, mỗi cặp chạy hai lượt:

| Cấu hình | Ca có thẻ khớp đủ đúng @5 mỗi lượt | Mốc dương đã biết trong shortlist mỗi lượt |
| --- | ---: | ---: |
| BM25 chunk | 1/12 | 11/12 |
| Dense chunk tiếng Anh | 1/12 | 11/12 |
| Dense chunk tiếng Việt | 2/12 | 3/12 |
| Hybrid chunk tiếng Anh | 1/12 | 11/12 |
| Hybrid chunk tiếng Việt | 1/12 | 11/12 |

Cả hai lượt có cùng số ca. Dense tiếng Việt có thêm ca `q26` về túi đeo vai, nhưng shortlist giữ ít mốc dương đã biết hơn trên mẫu này; khác biệt trong top 5 không chứng minh phương pháp chính xác hơn. Các truy vấn và mốc có nhãn lặp theo người và chỉ 19/121 bản ghi được ánh xạ đúng mốc, nên không suy rộng các tỷ lệ này sang toàn video hoặc dùng chúng làm precision. Kết quả chấm lại và danh sách chưa ánh xạ nằm trong `data/benchmarks/golden-v4-20261206/rescore-mapping-reviewed/`.

Phân tích thứ hạng lấy tiền tố 10/30/50 từ shortlist 50 đã lưu, trên 12 mốc dương ánh xạ được, cho kết quả giống nhau ở hai lượt:

| Cấu hình | @10 | @30 | @50 |
| --- | ---: | ---: | ---: |
| BM25 chunk | 7/12 | 11/12 | 11/12 |
| Dense chunk tiếng Anh | 8/12 | 10/12 | 11/12 |
| Dense chunk tiếng Việt | 0/12 | 0/12 | 3/12 |
| Hybrid chunk tiếng Anh | 7/12 | 10/12 | 11/12 |
| Hybrid chunk tiếng Việt | 3/12 | 8/12 | 11/12 |

Đây là phân tích tiền tố của trace, không phải chạy lại pipeline với giới hạn 10/30; không suy ra kết quả cuối hay độ trễ khi đổi ngân sách. Mẫu mốc dương này ít và không đầy đủ.

Chia theo clip, cả năm cấu hình đều có 0/5 ca dương MEVA-G509 và 0/1 ca MOT17-03 có thẻ đúng @5. Trên MOT17-05, dense tiếng Việt có 2/6 ca, bốn cấu hình còn lại có 1/6; cùng kết quả ở cả hai lượt. Với BM25, dense Anh và hai hybrid, cả 5 mốc dương MEVA-G509 đều có trong shortlist nhưng chưa có thẻ đúng @5, nên cần xem thêm xác minh và xếp hạng, không quy toàn bộ lỗi cho retrieval. Các con số theo clip cũng là thăm dò, không phải mẫu độc lập.

Đối chiếu trace BM25 lượt đầu ở G509: `q53` và `q54` xác minh đủ mốc gold 30 giây nhưng thẻ đứng đầu dùng mốc 12 giây của cùng track; `q03` xác minh đủ mốc gold 18 giây nhưng thẻ đầu dùng mốc 0 giây của cùng track. Đây có thể là kết quả hợp lệ, nhưng phải xem ảnh tại mốc trả về; cùng track không đủ để tự chuyển nhãn. Hai ca còn lại (`q64`, `q56`) có ít nhất một điều kiện `unknown` tại mốc gold trong trace. Các quan sát này chỉ giải thích lượt đã kiểm tra, không tự xác nhận toàn bộ các cấu hình.

## Sau lượt duyệt pool

Ở lượt duyệt đầu, người dùng đã chấm 245 cặp câu–ảnh xuất hiện dưới dạng thẻ khớp đủ trong top 5 của ít nhất một trong năm cấu hình: 157 `match`, 53 `mismatch`, 35 `unknown`. Sau đó người dùng đã duyệt bổ sung exhaustive và controlled; xem báo cáo tổng hợp. Các số này là cặp câu–ảnh, không phải người độc lập. Các thẻ khớp một phần chưa được chấm đầy đủ.

Để so sánh theo cặp, loại `q34`/MOT17-05 ở cả hai lần lặp khỏi **mọi** cấu hình vì hybrid Việt lỗi ở cả hai lượt. Mỗi cấu hình còn 168 lượt trên 84 cặp câu–clip. Đếm thẻ khớp đủ trong top 5 của từng lượt: `match` là đúng, `mismatch` là sai; `unknown` và `unjudged` nằm ngoài mẫu số precision. Số thẻ cùng ảnh có thể lặp giữa hai lượt và giữa các cấu hình.

| Cấu hình | Thẻ đúng | Thẻ sai | Không rõ | Precision trên thẻ rõ | Lượt có ít nhất một thẻ đúng |
| --- | ---: | ---: | ---: | ---: | ---: |
| BM25 chunk | 238 | 54 | 40 | 81,5% | 84/168 |
| Dense chunk tiếng Anh | 232 | 60 | 32 | 79,5% | 80/168 |
| Dense chunk tiếng Việt | 196 | 50 | 32 | 79,7% | 66/168 |
| Hybrid chunk tiếng Anh | 239 | 57 | 32 | 80,7% | 80/168 |
| Hybrid chunk tiếng Việt | 234 | 48 | 38 | 83,0% | 82/168 |

Không có thẻ khớp đủ `unjudged` trong phạm vi năm cấu hình và pool này. BM25 có nhiều lượt có thẻ đúng nhất, hybrid Việt có precision cao nhất và ít thẻ sai nhất trong bảng, nhưng độ chênh nhỏ, câu và ảnh lặp, tập không mù và hai lượt lỗi đã bị loại theo cặp. Theo từng clip, BM25 có 62 thẻ đúng và 10 sai ở MEVA-G509 so với hybrid Việt 60 đúng và 14 sai; tại MOT17-05 BM25 có 92 đúng và 24 sai, hybrid Việt 94 đúng và 14 sai. Số lượt không độc lập nên đây là mô tả thăm dò, không đủ khẳng định phương pháp ổn định nhất. Hai câu có `expected_handling` đề xuất cần làm rõ chưa được phân xử độc lập; các ca không tạo thẻ khớp đủ không làm thay đổi mẫu số precision này.

Nếu gộp trùng hai lượt theo cặp câu–ảnh trong từng cấu hình, số `match` / `mismatch` / `unknown` lần lượt là BM25 119/28/20, dense Anh 116/31/16, dense Việt 98/25/16, hybrid Anh 120/29/16 và hybrid Việt 117/24/19. Precision tương ứng 81,0%, 78,9%, 79,7%, 80,5% và 83,0%. Cách gộp này giảm đếm lặp giữa hai lượt nhưng các câu biến thể và nhiều mốc cùng người vẫn không độc lập.

Xét riêng 12 cặp câu–clip có mốc dương gold ánh xạ, nếu tính **bất kỳ thẻ top 5 được duyệt `match`** tại đúng mốc của thẻ (không bắt buộc trùng ID ảnh gold), mỗi lượt BM25, dense Anh và hai hybrid đạt 7/12; dense Việt đạt 6/12. Điều này giải thích vì sao đếm khớp đúng ID gold ở bảng trên thấp hơn; thẻ mới được chấm độc lập, không suy nhãn từ track. Hai phép đo trả lời hai câu hỏi khác nhau và đều bị giới hạn bởi các ca, mốc đã xem.

Trong 53 cặp câu–ảnh được đánh `mismatch`, câu về áo sáng màu `q25` chiếm 11 cặp, áo tối và jean xanh `q23` chiếm 6, và câu tìm quần jean `q29` cùng câu áo trắng `q03` mỗi câu 5. Trong 35 cặp `unknown`, `q29` chiếm 10 và câu túi đeo vai `q26` chiếm 7. Đây là phân bố nhãn theo pool, chưa chứng minh riêng nguyên nhân detector, caption, parser hay verifier. Kết quả chấm lại nằm tại `data/benchmarks/golden-v4-20261206/rescore-pool-reviewed/`; nhãn dương mới trong pool không được đưa vào mẫu số recall trên gold.

Theo `intent_group` trong pool gộp, nhóm áo sáng có 12 cặp `match`, 11 `mismatch`, 2 `unknown`; nhóm quần jean có 5 `match`, 5 `mismatch`, 10 `unknown`; nhóm túi đeo vai có 6 `match`, 2 `mismatch`, 7 `unknown`. Đây là phân bố của pool gộp, không phải so sánh độc lập theo phương pháp và không chứng minh nguyên nhân lỗi.

Một ca kiểm tra cụ thể cho thấy lỗi xác minh: `q25` tìm áo sáng màu tại G509, mốc 12 giây; ảnh được người dùng chấm `mismatch`, caption ghi áo polo xanh đậm, nhưng verifier trả `match` với lý do trích chính cụm áo polo xanh đậm. Lỗi xuất hiện ở dense Anh, dense Việt và hybrid Việt trong cả hai lượt có thẻ này. Đây là một ảnh lặp qua cấu hình/lần chạy, không phải sáu người; cần fixture hồi quy cho đối lập sáng/tối trước khi sửa quy tắc hoặc verifier. Không sửa mã ứng dụng trong snapshot đang so sánh. Đối chiếu trace cũng ghi nhận exhaustive hoàn thành `q34`/MOT17-05 ở lượt đầu sau khoảng 84 giây, trong khi hai lượt hybrid Việt hết thời gian chờ khi xác minh; chưa xác định nguyên nhân hai lượt lỗi.

Kiểm tra đường xử lý cho thấy `grounded` chấp nhận đoạn bằng chứng có mặt trong caption, nhưng việc đoạn trích có mặt không tự chứng minh quan hệ ngữ nghĩa sáng/tối. Đây là điều kiện cho phép lỗi trên lọt qua, không chứng minh tất cả lỗi `q25` có cùng nguyên nhân. Nếu sửa sau benchmark, fixture cần bao gồm áo tối đối chứng áo sáng và trường hợp không đủ bằng chứng để giữ `unknown`; chạy lại acceptance liên quan trên revision mới.

## Việc còn lại

1. Giữ `unknown`, các ánh xạ chưa chắc và quy ước màu được người duyệt ghi trong golden; xử lý mốc lệch chỉ sau khi kiểm tra thuộc tính tại chính mốc mới. Báo cả nhãn không ánh xạ và tỷ lệ bao phủ.
2. Không yêu cầu người dùng duyệt thêm. Giữ các thẻ khớp một phần, ảnh chưa chấm và nhãn xung đột là chưa thể kết luận.
3. Nếu triển khai tiếp, xử lý lỗi parser/verification có bằng chứng; dùng fixture hồi quy và đánh giá lại trên revision mới. Không gọi các bản dịch controlled hoặc `expected_handling` là gold đã được duyệt riêng.

Kho và kết quả riêng nằm trong `data/benchmarks/golden-v4-20261206/`, ngoài Git. Bản gốc golden không bị sửa. Kiểm thử sau khi bổ sung adapter, phép chấm lại và precision: `90 passed`; `git diff --check` đạt.
