# Benchmark tra cứu ngoại hình trong video

Đợt tiếp nối đối chiếu lại G421, thử prompt caption và kiểm tra ngoài MEVA trên MOT17. Xem [kết quả đợt 004](benchmark-followup-004.md).

## Giao thức

Phép thử truy xuất lấy snapshot SQLite của kho đã công bố. BM25, dense và hybrid dùng cùng kho, cùng truy vấn, giới hạn shortlist 30 mốc và tối đa 12 quan sát gửi Qwen xác minh. Ma trận có 11 cấu hình, gồm Qwen chấm toàn bộ và các tổ hợp phương thức, caption nguyên vẹn hoặc chunk, dense tiếng Việt hoặc tiếng Anh. Dashboard lưu kết quả từng phương án. [Spec 003](specs/003-caption-and-hybrid-search.md)

- Chế độ `--controlled` đưa cùng điều kiện Việt và Anh đã chuẩn bị vào mọi phương án để so truy xuất và xác minh. Chế độ mặc định gửi toàn bộ câu tiếng Việt qua bộ tách truy vấn của app.
- Phép thử caption gửi cùng các crop cho ba dạng đầu ra. Bản tự do thử hai prompt `free` và `free_visible`. Đo riêng tỷ lệ đọc được định dạng, đặc điểm tham chiếu được nhắc tới, chi tiết cần loại bỏ và thời gian.
- Hit khớp đủ @5 đếm một ca nếu top 5 có ít nhất một thẻ khớp đủ tại một mốc đã đối chiếu. Một track có thể có nhiều mốc hợp lệ. Recall shortlist tính theo các mốc đã xem. Vì chỉ xem một phần footage, các số đo mô tả tập pilot.
- `full_match_precision_at_k` tính trên các thẻ trong top k được hệ thống tuyên bố khớp đủ và có nhãn ảnh `match` hoặc `mismatch`: tử số là số thẻ `match`, mẫu số là tổng hai loại. Thẻ khớp một phần không tính; `unknown` và thẻ chưa chấm không vào mẫu số. Báo kèm số thẻ đã chấm và chưa thể kết luận. Chỉ số cũ `judged_precision_at_k` đo danh sách thẻ được chấm, không đo riêng tuyên bố khớp đủ.
- Chi phí model ước tính bằng tổng thời gian Ollama báo cáo nhân với đơn giá theo giờ, gồm cả lượt có đầu ra lỗi. Hóa đơn VM phụ thuộc tổng thời gian VM bật, ổ đĩa và mạng. Không quy đổi CPU trên Mac thành chi phí cloud.
- Lượt đầu có thể chứa thời gian tải model hoặc làm chỉ mục bổ sung. Lượt lặp dùng lại chỉ mục trong snapshot của đợt đo. Báo cáo ghi thứ tự ngẫu nhiên theo seed. Lượt đầu và lượt lặp là các nhóm cache quan sát được, vì benchmark chưa cưỡng chế Ollama nạp và dỡ model.

## Kết quả truy vấn tiếng Việt trên MEVA

Mỗi cấu hình có 16 lượt từ tám truy vấn và hai lần lặp. Sáu truy vấn có ít nhất một mốc dương. Snapshot có 114 caption cũ từ năm clip, Qwen3-VL 2B chạy trên NVIDIA L4 qua SSH/IAP và multilingual-e5-small chạy trên CPU của Mac. Đơn giá dùng trong phép tính là 0,88 USD/giờ theo mức hiển thị lúc chọn VM.

| Cấu hình | Ca dương khớp đủ @5 | p50 | p95 | Lượt Qwen TB | Chi phí model ước tính cho 16 lượt |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen chấm toàn bộ | 4/6 | 5,02 s | 55,31 s | 8,875 | 0,05180 USD |
| BM25 theo chunk | 3/6 | 1,03 s | 2,82 s | 2,375 | 0,00426 USD |
| Dense theo chunk, truy vấn Anh | 3/6 | 1,07 s | 2,87 s | 2,375 | 0,00424 USD |
| Hybrid caption nguyên vẹn, truy vấn Anh | 3/6 | 1,06 s | 2,84 s | 2,375 | 0,00431 USD |

Hai lần lặp cho kết quả khớp đủ theo ca giống nhau. Cả 11 cấu hình hoàn thành 16/16 lượt. Các cấu hình tối ưu đều có 3/6 ca dương khớp đủ và không có khớp đủ sai tại những mốc đối chứng đã xem. Hybrid caption nguyên vẹn và dense caption nguyên vẹn dùng truy vấn Anh có recall shortlist 97,2% trên các mốc dương, so với 94,4% của BM25 chunk. Chênh lệch đó chưa làm tăng số ca có thẻ khớp đủ.

Ca mất riêng so với chấm toàn bộ là áo tím và cổ áo trắng ở G421. Mốc đúng vẫn có trong shortlist. Các bước chuyển mô tả người dùng thành điều kiện và xác minh phải được xét cùng nhau để giải thích kết quả này. Hai ca không có khớp đủ trên mọi cấu hình là túi tối được yêu cầu cụ thể màu đen tại G329 và áo xanh nhạt, quần dài tại G336. Hệ thống dùng caption cũ và có thể thiếu bằng chứng trực tiếp để xác nhận một thuộc tính cụ thể.

**Quyết định pilot.** Giữ Qwen chấm toàn bộ làm mặc định vì đường tương tác đang mất một ca dương khi chuyển sang bất kỳ phương án tối ưu nào. BM25 chunk là lựa chọn thử chế độ nhanh, có p95 thấp nhất và không cần model embedding. Dense chunk truy vấn Anh có chi phí model ước tính thấp nhất, chỉ chênh khoảng 0,00003 USD với BM25 chunk trên 16 lượt. Mức chênh này cần thêm dữ liệu để kết luận ổn định.

Lượt xác nhận trên mã cuối hoàn thành **88/88 lượt** và lặp lại kết quả chất lượng **4/6** so với **3/6** ở các phương án tối ưu. p95 của hybrid caption nguyên vẹn dùng truy vấn Anh là **2,89 s** và BM25 chunk là **3,07 s** trong lượt xác nhận, cho thấy thứ tự độ trễ giữa các đường nhanh thay đổi giữa những mẫu nhỏ. Cấu hình dense chunk truy vấn Anh vẫn có chi phí model ước tính thấp nhất trong lượt này.

Mẫu nhỏ, cùng các ca được dùng khi sửa quy tắc và chưa có tập độc lập. Với 16 lượt mỗi cấu hình, p95 theo nearest-rank là lượt thành công chậm nhất. Đo truy vấn tới thẻ trên snapshot, và đo nạp video riêng. Không suy rộng độ chính xác hoặc mức tiết kiệm sang dữ liệu chưa kiểm tra.

## Kết quả với bộ điều kiện Việt–Anh cố định

Khi cấp cùng điều kiện cho tất cả cấu hình, cả 11 phương án đều đạt **4/6 ca dương khớp đủ @5** qua hai lần lặp. Ca cổ áo trắng khôi phục ở các đường truy xuất khi dùng bộ điều kiện chuẩn. Vì vậy cần đọc kết quả theo từng ca, cùng với cách chuẩn hóa điều kiện, trước khi chọn mặc định.

BM25 caption nguyên vẹn có p95 **2,45 s**. Hybrid caption nguyên vẹn với truy vấn Anh giữ recall shortlist **97,2%** và có chi phí model ước tính thấp nhất trong lượt cố định là **0,00217 USD**. Qwen chấm toàn bộ mất p95 **55,49 s** và **0,04971 USD** cho cùng 16 lượt. Lượt tương tác dùng câu tiếng Việt vẫn là căn cứ cho quyết định mặc định.

Trong các lượt phát triển, ca đối chứng G336 phát hiện cả đường chấm toàn bộ lẫn đường có truy xuất có thể xác nhận “quần dài” từ cụm `dark pants`. Sau khi siết bằng chứng về chiều dài và thử lại hai ca G336 ở đủ 11 cấu hình, không còn khớp đủ sai trên những mốc đối chứng của hai ca. Các lần đo được lưu riêng và kèm dấu vân tay của mã đã chạy.

## Kết quả caption

Bốn crop MEVA được xem trước khi chạy. Mỗi cấu hình chạy hai lần trên cùng crop, tổng cộng 32 lượt.

| Prompt | Đầu ra parse được | Bao phủ từ khóa tham chiếu | Lượt đưa cốc ở nền vào facts | p95 lượt thành công |
| --- | ---: | ---: | ---: | ---: |
| `free` · Văn bản tự do, prompt gốc | 8/8 | 100% | 0/2 | 1,32 s |
| `free_visible` · Tự do, yêu cầu chỉ ghi phần thấy rõ | 8/8 | 91,7% | 2/2 | 0,73 s |
| `json` · Fact theo schema | 8/8 | 100% | 2/2 | 1,31 s |
| `lines` · Mỗi fact một dòng | 4/8 | 100% trên lượt parse được | 2/2 | 0,50 s |

Giữ prompt tự do gốc và tách chunk bằng Python. Với crop G421 có cốc trên bàn, prompt này ghi cốc ở trên bàn và bộ tách loại cụm đó. Ba phương án kia đều có lượt nói người đang cầm cốc. Parser chỉ đọc cấu trúc nên không thể sửa một quan hệ model đã mô tả sai từ ảnh. Kết quả này kiểm tra một cảnh cụ thể, chưa đủ để chứng minh toàn bộ facts của prompt mặc định đều chính xác. Parser cũng lọc lời phủ định, chi tiết mơ hồ và đồ vật được mô tả nằm trên đùi khi không có quan hệ cầm rõ.

## Nạp và mở bằng chứng qua API

Thử nạp lại clip G507 dài 18 giây vào kho tách riêng bằng cấu hình caption mặc định, YOLO và ByteTrack trên Mac, Qwen trên L4. Lập chỉ mục mất **10,57 s** và tạo **5 quan sát**. Trace ghi **4,03 s** sinh caption và **2,54 s** cho dense index. Truy vấn hybrid “người cầm điện thoại và mặc quần jean xanh dương” mất **0,56 s**, trả thẻ khớp **2/2**. API trả ảnh bằng chứng và đoạn đầu video theo byte range cho thẻ đó. Đây là một lượt kiểm tra tích hợp.

## Hồi quy G421 về điều kiện “bé gái”

Tái hiện ảnh lỗi với truy vấn “Tìm bé gái mặc váy đỏ trong phòng chờ” và Qwen `qwen3-vl:2b-instruct`. Giữ nguyên caption của clip G421 đã công bố. Qwen chuẩn hóa “bé gái” thành `girl` và đánh khớp sai 5/6 mốc khi chấm theo hai lô gốc của truy vấn toàn kho. Khi chỉ ghép sáu mốc cần xem thành hai lô, kết quả là 4/6. Ở mốc 4 giây, một kết luận khớp trích caption bắt đầu bằng `A man is sitting on a couch`. Bước hậu kiểm cũ chấp nhận đoạn trích vì nó có trong caption. Tỷ lệ 33% trên thẻ biểu thị một trong ba điều kiện được chấm khớp.

Hai lượt qua API xét cùng 5 clip và 114 quan sát, mỗi lượt gọi Qwen 30 lần. Trước sửa, 9 quan sát bị đánh khớp “bé gái” và tạo 7 thẻ G421. Bản sửa chuyển cả 9 kết luận đã lưu thành chưa xác minh khi chạy lại phần hậu kiểm. Lượt API với Qwen thật sau sửa trả 114 kết luận chưa xác minh cho “bé gái” và 0 thẻ. Lượt trước mất 141,08 s, lượt sau mất 199,86 s. Số token đầu ra Qwen lần lượt là 20.453 và 28.701. Hai lượt có cùng số cuộc gọi, với đầu ra model khác nhau, nên cần phép đo lặp nếu đánh giá thay đổi độ trễ. Cụm “phòng chờ” ở cả hai lượt vẫn đi vào bộ điều kiện thay vì chọn camera.

Lưu phản hồi từng lô, trace API và `summary.json` tại `data/benchmarks/g421-subject-grounding/` ngoài Git. Đây là ca hồi quy với các mốc đối chiếu, chưa dùng để ước lượng độ chính xác của điều kiện độ tuổi trên cả tập video. [Tiêu chí RET-06](specs/003-caption-and-hybrid-search.md)

## Chạy lại

Chạy từ thư mục gốc repo. Với dữ liệu thật, cài `uv pip install -e '.[retrieval]'`, tạo manifest đối chiếu ảnh và đặt `FOOTAGE_OLLAMA_URL` nếu model chạy qua tunnel.

```sh
.venv/bin/python scripts/benchmark-hybrid.py retrieval --fixture --repeat 2
.venv/bin/python scripts/benchmark-hybrid.py retrieval \
  --library data/local --manifest path/to/retrieval-manifest.json \
  --controlled --repeat 2 --rate-per-hour 0.88 --currency USD
.venv/bin/python scripts/benchmark-hybrid.py caption \
  --manifest path/to/caption-manifest.json --repeat 2 \
  --rate-per-hour 0.88 --currency USD
```

Manifest tra cứu có mảng `cases` với `id`, `query`, `area`, `expected_evidence_ids` và `forbidden_full_match_ids`. Có thể thêm `camera`, `clip_id`, `start`, `end`, `judged_evidence_ids` và `criteria` dạng cặp Việt–Anh. Manifest caption có mảng `crops` với `id`, `path`, `required_aliases` và `forbidden_aliases`, mỗi nhóm alias chứa các cách gọi tương đương. [Manifest giả lập](../tests/fixtures/hybrid-pilot.json)

Mỗi đợt ghi `dashboard.html`, `summary.md`, `summary.csv`, `summary.json` và `rows.jsonl`. Mở HTML trực tiếp trong trình duyệt. Có thể dựng lại báo cáo từ dữ liệu đã lưu bằng `.venv/bin/python scripts/benchmark-hybrid.py report <thư_mục>`. Mặc định hàng đo lưu ID, kiểm đếm và thông tin model. Chỉ bật `--debug-inputs` khi cần giữ nội dung thử để đối chiếu. Trace app nằm ngoài Git trong kho local. [Mã benchmark](../scripts/benchmark-hybrid.py)
