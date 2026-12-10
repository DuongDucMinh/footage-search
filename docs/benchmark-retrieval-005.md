# Thử nghiệm truy xuất 005 · Qwen qua VPS và video M008

Ngày 05-12-2026. Câu hỏi: BM25, dense và hybrid có khác nhau về ứng viên và kết quả đối với câu tiếng Việt không? Đây là phép thử thăm dò, chưa đủ chọn cấu hình mặc định.

## Thiết lập

- Qwen3-VL 2B Instruct chạy trên VPS Google Cloud qua IAP SSH tunnel; E5 multilingual phiên bản `614241f622f53c4eeff9890bdc4f31cfecc418b3` chạy trên Mac. `chunk`, shortlist 50, tối đa 12 quan sát cần Qwen xác minh. So BM25, dense tiếng Anh, hybrid tiếng Anh và hybrid tiếng Việt; các cấu hình đều dùng Qwen tách câu tiếng Việt. Mỗi query chạy một lần, theo thứ tự xáo trộn.
- Hai bộ manifest từ thử nghiệm cũ: 8 query MOT17-09/10/11 và 8 query MEVA. Kết quả phụ thuộc các mốc trong manifest, không phải toàn bộ người trong video. Đợt MEVA chạy đồng thời với nạp M008 nên độ trễ không so trực tiếp với MOT17.
- Video mới `MOT17-08.mp4`, dài 20,83 giây, nạp vào kho riêng. YOLO/tracking và Qwen tạo 120 quan sát, 110 track ID; 0 lỗi parse caption. 7 query tiếng Việt và một số mốc tham chiếu được chọn bằng cách xem crop/video. Một số ảnh độ phân giải thấp khiến màu hoặc loại trang phục khó xác định; các mốc được chọn không bao phủ mọi người phù hợp. Nhiều ID track có thể thuộc cùng người, không coi là danh tính độc lập. Không có tập mốc âm đã gán nhãn trong manifest M008 nên không đo được precision hoặc số kết quả sai thực tế.
- Top 5 là thẻ trả về; tính một ca thành công khi có ít nhất một thẻ khớp đủ ứng với mốc tham chiếu. Shortlist recall trung bình trên các mốc tham chiếu của từng ca; không phản ánh recall trên toàn video. Bản dịch do model sinh có thể thay đổi theo lượt. Một số mốc khác cùng người có thể phù hợp nhưng không nằm trong manifest, dẫn đến đánh giá thiếu. Số lượt ít, chưa đo độ ổn định hoặc độ trễ công bằng với cache nguội/nóng.

## Kết quả

| Tập và cấu hình | Query | Ca có mốc tham chiếu khớp đủ @5 | Shortlist recall trung bình |
| --- | ---: | ---: | ---: |
| MOT17-09/10/11 · cả bốn cấu hình | 8, gồm 6 ca có tham chiếu | 1/6 | 100% |
| MEVA · cả bốn cấu hình | 8, gồm 6 ca có tham chiếu | 4/6 | 94,4% |
| MOT17-08 mới · cả bốn cấu hình | 7 | 4/7 | 92,9% |

Trên M008, các ca có thẻ tham chiếu khớp đủ là áo đỏ, áo tím, váy đen và áo trắng/quần đen. Ba ca chưa đạt là áo xanh/quần ngắn hồng, áo đen/quần jean xanh, áo xám/quần short trắng. Với áo xanh/quần ngắn hồng, caption một mốc ghi đúng `pink shorts`, nhưng Qwen dịch thành `short pink pants` và quy tắc hiện tại không khớp cụm `shorts`. Ở ca áo đen/quần jean xanh, caption mô tả áo `dark` tại một mốc và `dark green` tại mốc khác; ảnh nhỏ và tối làm nhãn màu đen không chắc. Ca áo xám/quần short trắng có caption `light-colored shorts`, chưa xác nhận trắng. Không quy những ca này riêng cho BM25: mốc tham chiếu đã vào shortlist của cả bốn đường.

Đợt riêng dùng 10 điều kiện viết tay trên caption của M002/M004, với 16 cặp query–camera có ít nhất một fact khớp biểu thức tham chiếu, cho recall fact @10 trung bình lần lượt 72,6% BM25, 74,0% dense Anh và 74,9% hybrid Anh; dense Việt 17,7%, hybrid Việt 44,0%. Đây là nhãn tự sinh từ caption, thiên về khớp từ và không đo đúng/sai theo video. Không gộp phép thử này với tập tham chiếu ảnh.

## Đọc kết quả

Hybrid không làm tăng số ca khớp đủ trong mẫu này. Điều đó không chứng minh hybrid kém hữu ích trên tập lớn hơn: shortlist 50 chứa hầu hết mốc tham chiếu, trong khi caption, dịch điều kiện và xác minh có thể là nút thắt. Không coi similarity giữa `dark` và `black` là bằng chứng xác nhận màu đen. Cần nhãn ảnh độc lập nhiều video, bao gồm mốc âm, kiểm tra đầu ra sai và lặp lại qua cùng ngân sách để so precision, recall và thời gian trước khi đổi mặc định.

Các thư mục kết quả cục bộ bị Git ignore: `data/benchmarks/retrieval-mot17-qwen-20261205/`, `data/benchmarks/retrieval-meva-qwen-20261205/`, `data/benchmarks/mot17-08-independent-20261205/`, và `data/benchmarks/retrieval-m002-m004-20261205/`. Bộ M008 có manifest trong thư mục riêng; hai bộ cũ dùng manifest hiện có tại `data/benchmarks/followup-004/mot17-retrieval-manifest.json` và `artifacts/hybrid-pilot/meva-retrieval-manifest.json`. Báo cáo Qwen lưu fingerprint, rows và summary. Video, crop và nội dung debug không đưa vào Git.
