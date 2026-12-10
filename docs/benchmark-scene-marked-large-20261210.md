# Pilot A/B mở rộng · crop-only và scene-marked

Ngày 10/12/2026, so sánh caption crop-only hiện tại với tùy chọn `scene_marked` trên nhiều video và track trong kho local. Mục tiêu là đo riêng việc giữ đặc điểm mục tiêu, gán nhầm đặc điểm của người khác và độ trễ. Đây là pilot khám phá; mẫu không đại diện cho toàn bộ footage.

## Thiết kế và kiểm tra tính công bằng

- Lấy 57 quan sát, mỗi quan sát từ một khóa `(run_id, track_id)` khác nhau, trên cả 10 video đang có caption. Không dùng lại 21 khóa của pilot nhỏ trước. Số mẫu theo video: G329 2, G336 2, G421 8, G507 1, G639 2, M002 9, M004 9, M012 8, M017 8, Mall1 8.
- Chọn có phân tầng theo giao bounding box: 19 mốc không giao, 12 giao nhẹ (`0 < r < 0.1`), 15 vừa (`0.1 ≤ r < 0.5`), 11 lớn (`r ≥ 0.5`). Với mỗi track, dùng mốc có giao lớn nhất trong các quan sát đã caption. Đây là thiết kế cố ý lấy nhiều trường hợp khó, không dùng để ước lượng tỷ lệ lỗi trong sử dụng bình thường.
- Hai reviewer AI độc lập gán nhãn ảnh trước khi xem caption, không có mã A/B. Họ ghi đặc điểm nhìn thấy của mục tiêu, đặc điểm chỉ thuộc người bên cạnh, phần bị che/mơ hồ và người có thể lặp lại qua clip. R1 ghi 135 target-attribute labels; R2 ghi 119 vì rubric gộp một số thuộc tính hoặc loại chi tiết không rõ. Hai bộ nhãn được giữ riêng; không lấy trung bình.
- Hai reviewer sau đó chấm caption độc lập theo bộ nhãn riêng của mình. Mã phương án bị giấu trong lượt chấm ban đầu. Các score R1 được khóa nguyên bản. Score R2 ban đầu bị ghi đè sau khi reviewer xem lại một số nhãn; R2 tái lập bảng per-sample từ ghi chú, khớp tổng ban đầu 100/119 và 104/119, nhưng không còn snapshot byte-for-byte. Vì vậy số R2 được trình bày như phép kiểm tra chéo thận trọng, với độ tin cậy hồ sơ thấp hơn R1.
- Crop JPEG của hai phương án giống hệt nhau theo SHA-256 cho từng mốc. Crop-only dùng caption `free_target` hiện hành. Scene-marked gửi cùng frame có khung xanh quanh target, tiếp theo là crop; prompt của nhánh này cũng yêu cầu dùng frame để xác định người trong khung. Vì prompt và số ảnh đầu vào cùng thay đổi, pilot đo cả gói thay đổi, không tách được tác dụng riêng của ảnh hay prompt.
- Dùng `qwen3-vl:2b-instruct`, digest `afc393e3572c07db0bc84aa460d928a16c75f3fbb9ca9e0dccc4fbd2dafb573e`, `temperature=0`, `num_ctx=4096`, `num_predict=160`. Gọi tuần tự theo thứ tự được xáo theo mẫu: 26 crop-first, 31 scene-first. Alias A/B cũng được xáo độc lập cho từng mốc; 36 mẫu có crop=A và 21 mẫu có scene=A. Phân tích nối lại bằng khóa per-sample, không cộng điểm theo alias.
- Có 114/114 phản hồi thành công. Lượt chạy sandbox bị từ chối trước khi gửi request được loại hoàn toàn. Tất cả crop và ảnh ngữ cảnh được lưu local trong `/tmp/footage-pilot-large`; video/database không bị thay đổi. Tunnel SSH tạm đã đóng sau inference.

## Kết quả

| Chỉ số | Crop-only | Scene-marked |
| --- | ---: | ---: |
| R1: đặc điểm mục tiêu giữ lại | 70/135 (51.9%) | 77/135 (57.0%) |
| R2: đặc điểm mục tiêu giữ lại, từ bảng ban đầu tái lập | 101/119 (84.9%) | 103/119 (86.6%) |
| R1: mẫu target-attribute scene thắng / hòa / crop thắng | 12 / 37 / 8 | — |
| R2: mẫu target-attribute scene thắng / hòa / crop thắng | 9 / 41 / 7 | — |
| Thời gian mỗi caption, trung vị | 1,019 ms | 1,372 ms |
| Thời gian mỗi caption, trung bình | 1,048 ms | 1,489 ms |
| Thời gian mỗi caption, p90 | 1,094 ms | 1,550 ms |
| R1: caption có ít nhất một transfer được chấm confirmed | 2/46 (4.3%) | 5/46 (10.9%) |
| R1: confirmed hoặc likely transfer | 2/46 (4.3%) | 7/46 (15.2%) |
| R2: likely transfer, chấm ban đầu tái lập | 2/50 (4.0%) | 2/50 (4.0%) |
| R2: possible hoặc likely transfer review | 8/50 (16.0%) | 10/50 (20.0%) |
| Caption có câu bị lặp theo hai reviewer | 3/57 | 25/57 |

**Định nghĩa lỗi transfer.** Mẫu số 46 (R1) hoặc 50 (R2) là số frame mỗi reviewer cho rằng có đặc điểm phân biệt được của người bên cạnh để đối chiếu. Tử số là số caption có ít nhất một đặc điểm mà reviewer chấm thuộc người khác. `Possible` được báo riêng vì không đủ căn cứ để gọi là lỗi đã xác nhận. Hai reviewer cùng đánh dấu người bên cạnh nhìn thấy tại 45 mẫu; trên tập giao nhau này, R1 giữ 2/45 crop-only và 7/45 scene-marked caption có transfer confirmed/likely. Kết quả giữa reviewer khác nhau, nên không gộp thành một tỷ lệ duy nhất.

Trong phân xử mù sau khi khóa score, R2 xem lại 19 trường hợp có bất đồng hoặc concern. Trong tập con được chọn này, reviewer đánh dấu likely transfer ở 5 caption scene-marked và 1 crop-only; thêm một possible ở mỗi nhánh. Đây là tập được chọn theo bất đồng, không phải mẫu số để ước lượng tỷ lệ.

Scene-marked giữ thêm 7 target attributes theo R1 và 2 theo R2, nhưng các reviewer cũng chấm nhiều transfer hơn hoặc nhiều concern hơn ở nhánh này. Mẫu đối chiếu gợi ý scene-marked có thể giúp model nhận ra người mục tiêu ở một số ảnh, nhưng không cho thấy giảm tỷ lệ caption gán nhầm người. Mức giữ thuộc tính tuyệt đối chênh lớn giữa R1 và R2 do rubric khác nhau; do đó chỉ nên đọc chênh lệch trong cùng reviewer.

## Độc lập mẫu và giới hạn

57 mẫu là 57 khóa run-track khác nhau, không đồng nghĩa 57 người độc lập. R1 phát hiện 11 mẫu có thể thuộc 5 cụm người lặp lại qua clip, gợi ý khoảng 51 người khác nhau nếu nhận dạng cụm đúng; R2 cũng ghi nhận một số hình ảnh có thể là cùng người. Một sample có bbox giao bằng 0 nhưng vẫn thấy người bên cạnh trong crop, cho thấy lỗi detector bỏ sót không được phép chấm là sạch. Hai reviewer có binary label neighbor-visible ở 45 mẫu giao nhau, nhưng khác nhau ở các mẫu còn lại; đồng thuận này không thay thế ground truth cấp pixel.

Đây là hai reviewer AI, không phải hai người đánh giá độc lập ngoài đời. Nhãn thủ công, đầu ra có thể gợi ý cách diễn đạt của nhánh; các nhóm track có thể phụ thuộc; model là một phiên bản Qwen trên một kho nhỏ. Không đo truy vấn end-to-end, recall trên tập nhãn đại diện, hoặc độ chính xác của người/track đã xác định độc lập. Bbox xanh chỉ giúp định vị người được track, không chứng minh các pixel trong crop thuộc người đó.

## Kết luận

Pilot này **không chứng minh scene-marked giảm nhầm người**. Scene-marked giữ thêm ít target facts, nhưng R1 ghi nhận confirmed/likely transfer tăng từ 2/46 lên 7/46; R2 không thấy chênh lệch ở likely transfer ban đầu, nhưng số concern possible/likely tăng từ 8/50 lên 10/50. Scene-marked cũng chậm hơn (trung vị +353 ms, p90 +456 ms) và tạo nhiều caption có câu lặp. Chưa đủ cơ sở bật làm mặc định. Giữ `FOOTAGE_CAPTION_CONTEXT=scene_marked` ở trạng thái opt-in cho đến khi có tập footage lớn hơn, nhiều người thực sự độc lập và đánh giá bởi người chấm độc lập.

Bản pilot nhỏ trước đó có bảng crop/scene bị đảo do cộng alias A/B đã xáo theo từng mẫu. [Báo cáo đã đính chính](benchmark-scene-marked-multitrack-20261210.md) giữ nguyên lỗi lịch sử và ghi kết quả đúng: crop-only 39/43, scene-marked 37/43.
