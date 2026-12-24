# Pilot A/B · đánh dấu người mục tiêu

Ngày 10/12/2026, so sánh caption crop-only với chế độ upload `scene_marked` trên dữ liệu đã lập chỉ mục trong kho local. Mục đích là xem ảnh toàn cảnh có khung mục tiêu giúp giảm gán nhầm người mà vẫn giữ được đặc điểm nhìn rõ.

**Đính chính:** phiên bản báo cáo ban đầu đảo cột crop-only và scene-marked. Mã X/Y được gán ngẫu nhiên riêng cho từng mẫu; bản tính trước đã gom điểm theo nhãn X/Y thay vì tra bảng arm từng mẫu. Bảng dưới đây đã tính lại trực tiếp từ `qa-scores-unblinded.json`: crop-only giữ 39/43, scene-marked giữ 37/43. Số latency đã được tính theo arm thật.

## Thiết kế

- Chọn trước 21 quan sát từ 7 clip, 21 khóa `(run, track)`: G421, G639, M002, M004, M012, M017 và Mall1; mỗi clip có 3 track khác nhau trong run.
- Chia theo tỷ lệ bbox intersection đã tính từ `tracks.json`: 6 slight, 7 moderate, 6 high và 2 không giao nhau. Đây là mẫu phân tầng có chủ đích, không phải mẫu đại diện cho toàn kho.
- Một người gán nhãn ảnh crop và ảnh ngữ cảnh trước khi xem caption. Nhãn ghi 43 đặc điểm mục tiêu nhìn thấy, đặc điểm chỉ thuộc người bên cạnh và vùng mơ hồ. Người chấm sau đó so các đầu ra với nhãn đã khóa; mã hóa arm X/Y được giữ đến khi khóa điểm. Đầu ra có thể gợi ý cấu hình qua cách diễn đạt, nên việc chấm vẫn có rủi ro thiên lệch.
- Cùng crop JPEG được dùng ở cả hai arm, xác minh bằng SHA-256. Arm crop-only gọi đường caption `free_target` hiện hành. Arm scene-marked gọi `caption_scene_marked`, đưa ảnh toàn cảnh cùng mốc có khung xanh trước rồi crop đó; prompt của arm này cũng khác và yêu cầu dùng ảnh toàn cảnh để xác định người trong khung. Vì cả prompt và số ảnh đầu vào thay đổi, kết quả đo tổ hợp hai thay đổi, không tách riêng được tác động của từng yếu tố.
- Model `qwen3-vl:2b-instruct`, digest `afc393e3572c07db0bc84aa460d928a16c75f3fbb9ca9e0dccc4fbd2dafb573e`, nhiệt độ 0, `num_ctx=4096`, `num_predict=160`. Gọi tuần tự; thứ tự crop/scene được xáo trộn theo mẫu với seed `20261211`, ánh xạ X/Y được xáo trộn độc lập. Có 42/42 lượt thành công, không retry.
- Một lượt chạy đầu có lỗi thiết kế: crop luôn được gọi trước và X/Y gắn cố định với arm. Lượt này bị loại hoàn toàn khỏi chấm; kết quả dưới đây chỉ dùng lượt chạy lại đã xáo trộn.

## Kết quả

| Chỉ số | Crop-only | Scene-marked |
| --- | ---: | ---: |
| Đặc điểm mục tiêu được giữ lại theo nhãn | 39/43 (91%) | 37/43 (86%) |
| Đặc điểm giữ lại khi loại các cụm track có thể tương quan F04–F06 và F14–F15 | 29/33 (88%) | 27/33 (82%) |
| Thời gian mỗi lượt, trung vị | 660 ms | 682 ms |
| Thời gian mỗi lượt, trung bình | 747 ms | 902 ms |
| Thời gian mỗi lượt, p90 | 958 ms | 1.338 ms |

Crop-only giữ lại nhiều hơn hai đặc điểm so với scene-marked ở cả bảng đầy đủ lẫn phân tích độ nhạy. Chênh lệch nhỏ, và F10/F18 cùng chi tiết mũ ở F03 phụ thuộc cách diễn giải; một chi tiết mơ hồ bị loại khỏi mẫu số.

Rà soát gán nhầm đặc điểm người bên cạnh ghi nhận: scene-marked có khả năng chuyển đặc điểm tại F04 (ba lô đen) và F15 (áo đen/quần jean xanh), cùng dấu hiệu chưa chắc tại F12, F21 và F05. Crop-only có dấu hiệu chưa chắc chuyển mũ vàng tại F19 và mũ đỏ tại F18. Đây là nhận xét định tính của một người chấm, không phải tỷ lệ được xác nhận độc lập. F05 không có bbox intersection nhưng crop nhìn thấy người bên cạnh, cho thấy detector bỏ sót vẫn có thể gây nhầm.

## Giới hạn và quyết định

21 quan sát không tương đương 21 người độc lập: F04–F06 có thể là một người bị chia track, F14–F15 có thể tương quan. Sau khi bỏ hai cụm này còn 15 quan sát, 33 nhãn mục tiêu. Chỉ một người gán nhãn và một người chấm; model có thể không hoàn toàn ổn định dù `temperature=0`. Mẫu được chọn để có overlap, nên không ước lượng được tỷ lệ lỗi trong sử dụng thông thường. Pilot cũng chưa đo truy vấn end-to-end hoặc precision/recall trên tập ground truth lớn.

Trong mẫu này, crop-only giữ thêm hai nhãn mục tiêu so với scene-marked. Scene-marked đồng thời có thêm vài khả năng gán nhầm thuộc tính người cạnh. Bằng chứng hiện tại **chưa đủ để kết luận scene-marked tốt hơn**. Giữ chế độ này ở trạng thái opt-in; không đổi mặc định. Cần thêm nhiều video, nhiều người độc lập và hai người chấm trước khi quyết định áp dụng rộng.

Chế độ thử hiện chỉ có ở upload với `FOOTAGE_CAPTION_CONTEXT=scene_marked` và `FOOTAGE_CAPTION_STYLE=free_target`; chưa áp dụng cho live. Xem cấu hình trong [setup](setup.md#cấu-hình-môi-trường). Artifact ảnh và caption theo mẫu được giữ ngoài Git; báo cáo này chỉ lưu số tổng hợp và ID mẫu ngắn.
