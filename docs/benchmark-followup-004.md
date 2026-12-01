# Follow-up 004 · Tra cứu tiếng Việt trên MEVA và MOT17

## Câu hỏi và cách đo

- G421 mất ở tầng nào khi mốc đúng đã vào shortlist, và đường BM25 có thể khôi phục ca đó trong cùng ngân sách xác minh không.
- Prompt VLM nào giữ được đặc điểm nhìn rõ khi bỏ vật nền ngay trong caption thô.
- Cấu hình chọn trên MEVA có lập chỉ mục và tra cứu được trên video mới với chất lượng và độ trễ quan sát được hay không.

MEVA dùng snapshot pilot, 8 câu tiếng Việt, trong đó 6 ca dương, shortlist 30, ngân sách xác minh 12 quan sát và seed 42. Dùng top 5 theo thẻ. Một ca dương thành công khi có ít nhất một thẻ khớp đủ tại một mốc tham chiếu. Điều kiện phải cùng được chứng minh trên một quan sát. Đối chứng dùng các mốc đã xem. Tỷ lệ trên mẫu này mô tả pilot.

Điều kiện đổi mặc định đặt trước khi chạy MOT17 gồm khôi phục G421, giữ từng ca baseline tìm đúng, 0 khớp đủ sai trên mốc đối chứng, giảm ít nhất 50% lượt Qwen trung bình và 30% cả p50 lẫn p95 trong phép đo ghép cặp thành công. Ghi lỗi riêng. Điều kiện cho phần caption được xét trong caption thô và facts, gồm bỏ vật chỉ ở nền, giữ vật thật sự có quan hệ với người và giữ đặc điểm còn thiếu ở trạng thái chưa xác minh.

## MEVA · Ca cổ áo trắng tại G421

Replay giữ nguyên snapshot và mốc 8 giây. ID bằng chứng là `522ecff46d6241e0813aca90b12be934`. Caption lưu sẵn ghi áo trên màu tím đậm và áo có cổ trắng bên dưới. Cả hai lượt với từng cấu hình cho cùng kết luận.

| Phép thử | Điều kiện tiếng Anh cho “áo tím” | Mốc vào shortlist | Kết quả tại 8 s |
| --- | --- | --- | --- |
| Câu tiếng Việt trước sửa | `purple clothing` | Có | 1/2. Áo tím chưa xác minh, cổ áo trắng khớp. |
| Điều kiện tham chiếu | `purple upper-body clothing` | Có | 2/2 |
| Câu tiếng Việt sau sửa | `purple upper-body clothing` | Có | 2/2 |

Từ `clothing` một mình không định danh vùng áo trong quy tắc. Theo trace trước sửa, một điều kiện vẫn chưa xác minh dù mốc được gửi Qwen. Sau sửa, prompt tách câu giữ vùng trang phục của “áo” và giữ màu gắn với từng bộ phận. Quy tắc có thể xác nhận áo tím tại đúng mốc. Ca chiếc cốc dùng một crop khác để kiểm tra caption VLM.

## MEVA · So cấu hình tra cứu sau sửa parser

| Phương pháp | Ca dương khớp đủ @5 | Lượt thành công | p50 | p95 | Lượt Qwen TB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen chấm toàn bộ | 4 ca được tìm trong ít nhất một lượt | 15/16 | 4,97 s | 52,82 s | 7,63 |
| BM25 theo đặc điểm | 4/6 trong mỗi lượt | 16/16 | 0,64 s | 2,99 s | 2,25 |
| Hybrid chunk, dense tiếng Anh | 4/6 trong mỗi lượt | 16/16 | 0,71 s | 3,06 s | 2,25 |
| Hybrid caption nguyên vẹn, dense tiếng Anh | 4/6 trong mỗi lượt | 16/16 | 0,95 s | 4,91 s | 2,25 |

Ba đường nhanh đều khớp đúng bốn ca từng được xác nhận trong pilot 003 và có 0 khớp đủ sai tại các mốc đã đánh dấu. Qwen chấm toàn bộ lỗi ở một lượt ca hoodie hồng. Lỗi giữ trong rows và không được tính vào p50/p95. Trên 15 cặp mà cả exhaustive và BM25 cùng thành công, p50 giảm từ 4,97 xuống 0,88 giây, p95 giảm từ 52,82 xuống 2,99 giây và lượt Qwen trung bình giảm từ 7,60 xuống 2,33. Với dưới 20 lượt, p95 nearest-rank chính là giá trị lớn nhất. Hai ca G329 túi cần màu đen và G336 áo xanh nhạt với quần dài vẫn hụt.

BM25 theo đặc điểm được chọn cho MOT17. Các phương án nhanh giữ cùng ca, có cùng lượt Qwen trung bình, và BM25 có độ trễ quan sát tốt nhất trong lượt này. BM25 cũng không cần index vector. Hybrid toàn caption giữ 35/36 mốc shortlist so với 34/36 của BM25, cùng kết quả truy vấn khớp đủ.

## MEVA · So prompt caption thô

Giữ bốn crop, cùng model và parser của từng dạng. Nhóm từ tham chiếu là chỉ số bao phủ. Quan hệ giữa vật và người phải được đọc thêm trên ảnh và caption.

| Prompt | Lượt | Parse | Bao phủ từ khóa | Nhắc cốc trên crop đối chứng trước khi tách | Cốc đi vào facts |
| --- | ---: | ---: | ---: | ---: | ---: |
| `free` | 12 | 12/12 | 100% | 3/3 | 0/3 |
| `free_grounded` | 12 | 12/12 | 83,3% | 3/3 | 0/3 |
| `free_visible` | 12 | 12/12 | 91,7% | 3/3 | 3/3 |
| JSON | 12 | 12/12 | 100% | 3/3 | 3/3 |
| Mỗi fact một dòng | 12 | 6/12 | 100% trên lượt đọc được | 3/3 | 3/3 |
| `free`, đối chứng cho lượt prompt mới | 8 | 8/8 | 100% | 2/2 | 0/2 |
| `free_target`, cùng lượt đối chứng | 8 | 8/8 | 100% | 0/2 | 0/2 |

`free_target` yêu cầu mô tả trang phục nhìn rõ, chỉ ghi vật khi thấy bằng chứng nắm hoặc đeo, và loại vật đặt trên bề mặt. So trực tiếp với prompt gốc, median sinh caption và parse là 0,67 so với 0,91 giây, cả hai đều một lượt gọi VLM mỗi crop. Prompt được chọn cho lần nạp MOT17 dựa trên bài kiểm tra chiếc cốc và độ bao phủ. Đọc caption thô vẫn thấy một số mô tả dùng “holding” cho túi đeo vai, nên không xem điểm nhóm từ 100% là bằng chứng nhận đúng mọi quan hệ.

## MOT17 · Thử nghiệm độc lập

Ba sequence MOT17-09, MOT17-10, MOT17-11 lấy từ mục sequence gốc của MOTChallenge, mỗi video dài 17,5, 21,8 và 30,0 giây. Các MP4 máy chủ cung cấp có kích thước 960 × 540, 30 FPS. Dùng nguyên video. Nhãn MOT17 chỉ dùng để đối chiếu vị trí và track ở mốc đã chọn, còn thuộc tính được đối chiếu thủ công trên ảnh. Danh sách câu và mốc nguồn được ghi trước khi nạp video vào app.

Nguồn và điều kiện sử dụng được ghi bởi [MOT17, MOTChallenge](https://motchallenge.net/data/MOT17/) và [MOTChallenge: A Benchmark for Single-Camera Multiple Target Tracking](https://arxiv.org/abs/2010.07548). Bản lưu của MOTChallenge ghi CC BY-NC-SA 3.0 và nêu khả năng áp dụng điều khoản của nguồn thứ ba theo từng sequence.

Kho riêng bắt đầu trống. Nạp bằng /api/clips và worker thật. FFmpeg chuẩn hóa 24 FPS, YOLO11n và ByteTrack chạy với tần số 6 Hz, Qwen3-VL 2B trên L4 sinh caption theo chu kỳ 4 giây mỗi track, sau đó Python tách facts và lập chỉ mục. Tra cứu A/B dùng cùng kho đã lập chỉ mục. Phép nạp và hỏi dùng FastAPI TestClient, cộng kiểm tra API ảnh bằng chứng và HTTP Range video. Độ trễ đo đến phản hồi từ backend.

### Nạp, tracking và lập chỉ mục

| Video | Thời lượng nguồn | Upload đến sẵn sàng | Chuẩn hóa | Detection + tracking | VLM | Tách facts | Chuẩn bị index | Quan sát |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| MOT17-09 | 17,50 s | 63,13 s | 0,45 s | 2,79 s | 58,37 s | 19,64 ms | 14,37 ms | 68 |
| MOT17-10 | 21,80 s | 100,23 s | 0,63 s | 2,63 s | 95,91 s | 27,76 ms | 11,53 ms | 117 |
| MOT17-11 | 30,00 s | 74,88 s | 0,88 s | 3,02 s | 69,85 s | 22,70 ms | 15,42 ms | 83 |
| Tổng | 69,30 s | 238,25 s | 1,96 s | 8,44 s | 224,13 s | 70,10 ms | 41,33 ms | 268 |

Cả ba video sẵn sàng, 268 lượt caption không có lỗi request và worker ghi 0 lỗi parse caption. Tốc độ nạp đo được bằng khoảng 3,44 giây xử lý trên mỗi giây video và VLM chiếm 94,1% thời gian từ upload đến sẵn sàng. Clip MOT17-10 ngắn hơn MOT17-11 nhưng có 117 quan sát so với 83 nên tốn thời gian VLM hơn. Mốc nguồn của cả 6 mục tiêu có bbox từ YOLO/ByteTrack giao với bbox MOT17 ở IoU từ 0,56 đến 0,97. Đây là kiểm tra các mốc đã chọn và kho đã nạp, chưa phải độ chính xác detection hoặc tracking trên toàn video.

Lần điều phối chung dừng sau lập chỉ mục vì tên biến `status` trùng biến chỉ đọc của zsh. Lần chạy tra cứu khởi động lại từ chính kho đã xuất bản. Video và quan sát được giữ nguyên, thời gian nạp vẫn lấy từ lượt đầu.

### Tra cứu và mở bằng chứng

| Phương pháp trên kho vừa nạp | Lượt hoàn thành | Ca dương rõ khớp đủ @5 mỗi lần lặp | p50 | p95 | Lượt Qwen TB |
| --- | ---: | ---: | ---: | ---: | ---: |
| BM25 theo đặc điểm | 16/16 | 3/5 | 0,39 s | 0,85 s | 1,25 |
| Qwen chấm toàn bộ | 16/16 | 3/5 | 32,02 s | 42,61 s | 22,75 |

Cùng 16 cặp thành công, BM25 giảm 94,5% lượt Qwen trung bình và 98,0% p95. Search benchmark đo từ lúc đưa câu vào backend, gồm parser, lấy scope, shortlist, xác minh và xếp thẻ. Lượt đầu/lặp có thể khác về cache và thời gian tải model. Với 16 lượt, p95 là lượt thành công chậm nhất. Tổng token prompt của hai đường lần lượt là 5.514 và 126.320. Tổng token đầu ra lần lượt là 628 và 70.827.

| Ca | Mốc nguồn | BM25 và Qwen chấm toàn bộ ở hai lượt |
| --- | ---: | --- |
| MOT17-09 · áo xanh dương, mũ lưỡi trai trắng | 4 s | Đạt. Cả hai mở mốc 4 s. |
| MOT17-09 · áo khoác xanh lá, túi đen | 4 s | Hụt mốc tham chiếu. BM25 nhận áo khoác ở mốc đúng nhưng không xác nhận túi. |
| MOT17-10 · áo đen, ba lô đen | 7 s | Hụt mốc tham chiếu. Quan sát gần nhất có đủ bằng chứng được lấy ở 9,833 s. BM25 vào shortlist nhưng giữ ba lô chưa xác minh. Qwen xác nhận mốc đó rồi chọn một mốc sớm hơn của track, có crop hẹp nên không đủ bằng chứng nhìn thấy ba lô. |
| MOT17-11 · áo đỏ, quần dài màu be | 4 s | Cả hai trả thẻ có vùng ảnh đúng. BM25 mở mốc 8 s. Điều kiện Anh của cả hai bị mất từ “dài”, vì vậy bài kiểm tra giữ ngữ nghĩa chưa đạt. |
| MOT17-11 · áo trắng, quần đen | 4 s | Đạt. Cả hai tìm đúng mục tiêu ở 1 s. |
| MOT17-10 · áo đen, túi xanh lá | 7 s | Ca thăm dò. Màu xanh thấy ở ảnh nguồn nhưng loại vật và quan hệ cầm chưa đủ rõ. Cả hai không trả khớp đủ. |

Báo cáo máy tính 3/6 nếu tính cả ca túi xanh theo manifest ban đầu. Khi xem lại ảnh nguồn trước khi tra cứu, loại vật xanh ở MOT17-10 chưa xác nhận được. Điểm chính vì vậy là 3/5 ca dương rõ. Các mốc và kết quả gốc đều được giữ. Hai ca đối chứng ghép thuộc tính qua người không đi vào mẫu số dương.

Kiểm tra trực tiếp các thẻ 100% trong top 5 của hai lượt, đếm theo từng lần trả về, kể cả khi cùng một thẻ xuất hiện lại:

| Phương pháp | Ảnh xác nhận được | Ảnh hoặc quan hệ chưa đủ bằng chứng | Sai theo ảnh hoặc trích dẫn khác vật |
| --- | ---: | ---: | ---: |
| BM25 theo đặc điểm | 10 | 2 | 0 |
| Qwen chấm toàn bộ | 12 | 4 | 12 |

BM25 không xác nhận sai các mốc đối chứng ghép người đã chọn. Hai thẻ còn thiếu bằng chứng là cùng một crop ở 22,5 giây qua hai lần lặp, có áo ngoài đen chấm trắng và vùng tay áo trong sáng màu nhỏ. Đường Qwen chấm toàn bộ trả ca đối chứng áo khoác xanh và mũ trắng thành khớp đủ trong cả hai lần, lấy “white shirt” làm trích dẫn cho mũ. Bảng kiểm trực tiếp mở rộng ra mọi thẻ đủ trong top 5 đã trả. Nó có mẫu số khác số mốc đối chứng bổ sung của dashboard và không cho phép suy rộng precision cho cả video.

Cả ba lần gọi API tra cứu theo camera trả HTTP 200. API chi tiết và ảnh trả 200, video trả 206 với đúng 4.096 byte được yêu cầu ở mỗi camera. Ca túi xanh trả thẻ 1/2 và điều kiện thiếu bằng chứng ở trạng thái `unknown`. Kiểm tra này xác nhận đường API và mốc thẻ. Thao tác seek của player trên trình duyệt chưa được đo trong đợt này.

### Phân tích các ca hụt

Phát lại sau phép đo chính, giữ nguyên ảnh, caption, index và ngân sách. Chỉ thay bộ điều kiện tham chiếu. Mỗi ca chạy hai lần.

| Ca | Thay đổi ở phép đối chiếu | Kết quả |
| --- | --- | --- |
| MOT17-09 túi đen | Căn theo fact nhìn thấy `black handbag` trong quan sát 4 s | 2/2 lượt trả đúng. Câu ban đầu dịch `black bag`. Quy tắc BM25 hiện thiếu ánh xạ kiểu túi xách vào điều kiện túi chung. |
| MOT17-10 ba lô đen | Dùng `carrying a black backpack` tương ứng cách fact biểu diễn đồ đeo lưng | 2/2 lượt trả đúng. Câu gốc sinh `wearing a black backpack` và bị loại ở quy tắc quan hệ. Một sửa đổi sau này cần giữ bằng chứng đeo trên người khi truy vấn yêu cầu “đeo”. |
| MOT17-11 quần dài màu be | Giữ đủ `beige long pants` | 0/2 lượt khớp đủ. Caption mốc đúng ghi `beige pants` nhưng thiếu thông tin chiều dài cần để xác minh. |

Đây là phép đo chẩn đoán dùng điều kiện đã xem trước. Chỉ số này không được cộng vào kết quả end-to-end và không được dùng để lựa chọn lại cấu hình trên MOT17.

Một phép đo bổ sung chạy prompt gốc và `free_target` trên cùng 5 crop từ 5 ca rõ, mỗi prompt hai lượt. Median sinh và parse lần lượt là 1,01 và 0,68 giây. Bao phủ alias sau tách là 35% và 100%. Chênh lệch chịu ảnh hưởng từ cách viết, danh sách alias và cách tách fact. Ở ca áo xanh, prompt gốc có mô tả áo polo xanh đúng trong caption và facts nhưng cụm dài hơn danh sách alias; ở ca túi đen, caption gốc nhắc túi nhưng parser bỏ cụm “has a black shoulder bag”. Bảng này đánh giá mức giữ đặc điểm của hồ sơ sau parse và ích lợi của lối ghi hợp với parser. Nó không đo độ chính xác VLM tổng quát hoặc số ca của một lượt nạp toàn bộ bằng prompt gốc.

## Quyết định

**Ưu tiên BM25 theo đặc điểm và `free_target` cho chế độ thử. App chưa đủ căn cứ để đổi mặc định.** BM25 đạt ngưỡng tốc độ và lượt Qwen, đồng thời giữ ba ca dương rõ mà Qwen chấm toàn bộ tìm được trên MOT17. Tập độc lập còn hai ca hụt do tên loại vật và quan hệ, một ca mất bổ nghĩa khi tách câu và một crop thiếu bằng chứng được gắn khớp đủ. Các lỗi này ảnh hưởng trực tiếp đến quy tắc mỗi thuộc tính phải được xác nhận tại cùng mốc. Ưu tiên tiếp theo là giữ bổ nghĩa khi tách câu, kiểm chứng ánh xạ loại vật và quan hệ đeo/mang dựa trên bằng chứng, rồi thử lại trên một tập mốc độc lập. Thời gian nạp cho thấy tối ưu số lượt sinh caption có tiềm năng tác động lớn hơn tối ưu BM25 index ở cấu hình này.

Kiểm chứng trên revision đang làm việc gồm 43 kiểm thử tự động và 110 lượt benchmark giả lập qua đủ 11 cấu hình. Mã nguồn ứng dụng, runner và manifest được lưu dấu vân tay trong từng summary. File JSONL giữ cả lượt lỗi và đầu ra debug cho phép thử dữ liệu công khai.

Hồ sơ cục bộ ở `data/benchmarks/followup-004/`. Mỗi lượt có dashboard, summary JSON/CSV và rows JSONL. Chỉ mục hiện vật là `RUN-INDEX.md`. Gói `artifacts/hybrid-followup/footage-search-followup-004.zip` chứa báo cáo, số đo, kết quả từng lượt, manifest và đoạn mã tái lập. Video và ảnh crop được giữ trong kho cục bộ để đối chiếu nguồn.
