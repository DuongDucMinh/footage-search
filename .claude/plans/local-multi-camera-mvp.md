# Kế hoạch triển khai MVP · Tra soát nhiều camera trên Mac

## Kết quả cần bàn giao

Một ứng dụng web local chạy trên Mac. Người dùng nạp clip công khai từ nhiều camera, tra cứu ngoại hình bằng tiếng Việt trong cả khu vực hoặc theo camera/clip, rồi chọn thẻ xếp hạng để mở video tại mốc bằng chứng. Các tiêu chí MVP-01 đến MVP-08 nằm trong [spec 002](../../docs/specs/002-local-multi-camera-mvp.md).

MVP đã chạy thử trên Mac. Xem [bằng chứng demo](../../docs/project.md#bằng-chứng-demo-local) và [kế hoạch thử caption và hybrid search](hybrid-search-pilot.md) cho đợt tiếp theo. Các bước bên dưới ghi lại kế hoạch ban đầu.

## Thiết kế đề xuất

- **Một ứng dụng và một worker local.** Dùng Python, FastAPI, SQLite và giao diện web đơn giản. Clip và ảnh bằng chứng lưu trên đĩa. Backend tiếp nhận job và phục vụ tra cứu, worker chạy model ngoài luồng xử lý HTTP. Tách cấu hình đường dẫn, model và thiết bị để có thể chuyển bước lập chỉ mục sang máy khác sau này. Hợp đồng nằm trong [kiến trúc](../../docs/architecture.md#hợp-đồng-cho-mvp-local).
- **Lập chỉ mục một lần trên mỗi clip.** Chuẩn hóa video sang định dạng trình duyệt phát nếu cần. Chạy detector/tracker cho lớp người, chọn các frame theo track và dùng VLM có sẵn để tạo mô tả mở và ghi nhận vùng bị che khi quan sát được. Thử YOLO11n/ByteTrack và một VLM nhỏ chạy native trên Mac như Qwen3-VL 2B. Đây là baseline đề xuất. Chốt model, runtime và mật độ lấy mẫu sau khi xem chất lượng crop, log thời gian và bộ nhớ trên một clip đại diện.
- **Tra cứu trên chỉ mục đã lưu.** Tách câu tiếng Việt thành điều kiện có thể đối chiếu. Lọc phạm vi trước. Với kho demo nhỏ, ưu tiên chấm trên tập quan sát đã lọc để giữ được ứng viên chỉ khớp một phần. Nếu cần rút gọn tập ứng viên, so ngữ nghĩa theo từng điều kiện rồi hợp ứng viên trước khi chấm. Bộ chấm trả trạng thái cùng căn cứ trong quan sát, còn mã ứng dụng tính điểm, nhóm track và sắp xếp. Không suy ra trạng thái trái mô tả chỉ từ việc caption bỏ sót chi tiết. Khi tìm, không chạy lại VLM trên video.
- **Hai màn hình.** Kho clip hiển thị khu vực, camera và trạng thái job. Màn hình tra cứu có bộ lọc, danh sách thẻ và phần chi tiết phát video. Dùng API và trang local thật làm đường kiểm tra tích hợp.

## Thứ tự triển khai

| Bước | Đầu ra và cách kiểm tra | Phụ thuộc |
| --- | --- | --- |
| 0 · Kiểm tra dữ liệu | Lấy hai clip RGB đầu tiên từ `school`, `G639` và `G336`, từ [danh sách Kitware](https://raw.githubusercontent.com/Kitware/MEVID/main/mevid-v1-video-URLS.txt). Thử tải, giải mã, kiểm tra người nhìn đủ rõ, giờ ghi, nguồn gốc và khả năng mở đúng offset. Đổi clip nếu góc xa hoặc decode lỗi. Ghi dẫn nguồn MEVA và giữ footage ngoài Git. | Bắt đầu ngay. Chất lượng hai clip chưa được kiểm tra. |
| 1 · M1 tra cứu bằng fixture | Tạo hợp đồng dữ liệu, fixture và entry point tra cứu. Kiểm tra phạm vi, `unknown`, trạng thái trái mô tả, điểm và xếp hạng trên fixture qua test runner. Giữ AC-01–06 của [spec 001](../../docs/specs/001-search-by-appearance.md) làm ca đối chứng về khớp đầy đủ. Nghiệm thu MVP-02/04/05 và phần logic của MVP-03. | Có thể làm cùng bước 0 sau khi thống nhất hợp đồng. |
| 2 · M2 nạp clip và lập chỉ mục | Qua luồng nạp thật, tạo clip sẵn sàng và quan sát có thể tìm trong cùng kho. Thử video lỗi hoặc worker bị gián đoạn, kiểm tra cách thử lại và khả năng tra cứu lần xử lý đã công bố. Ghi thời gian detector/tracker, VLM và tổng thời gian nạp đến sẵn sàng. Nghiệm thu MVP-01. | Video kiểm tra và hợp đồng quan sát. |
| 3 · Tích hợp thẻ và player | Trên trình duyệt, nạp hoặc chọn clip, tìm tiếng Việt qua API, đổi bộ lọc, xem trạng thái từng điều kiện và mở đúng mốc của hai nguồn. Nghiệm thu MVP-02/03/04/05/06 qua đường tích hợp. | Bước 1 cho điểm và thẻ. Bước 2 cho dữ liệu video thật. |
| 4 · Demo trên Mac | Tái lập từ hướng dẫn README. Chạy kiểm thử tự động và demo với MEVA, mở một số thẻ để đối chiếu tại chỗ. Ghi clip, model, cấu hình, thời gian nạp và tìm, kết quả theo ID và lỗi còn mở. Nghiệm thu MVP-07. | Bước 3. |

## Điều kiện hoàn thành và quyết định khi triển khai

- **Kiểm tra hành vi** bằng fixture nhỏ, gồm điều kiện rời mốc, scope track, ca 100%/67%/33%, nguồn chưa sẵn sàng và giới hạn giờ ghi. **Kiểm tra sản phẩm** bằng một lượt demo nhiều camera MEVA, không lập tập nhãn thủ công hay đặt ngưỡng recall. Cách làm này kiểm chứng luồng và các thẻ đã xem, chưa đo mức bỏ sót toàn bộ video.
- Nếu caption thiếu các chi tiết dễ thấy, xem lại crop, cách chọn frame và prompt trước khi thử VLM lớn hơn. Nếu lập chỉ mục quá chậm, dùng log từng bước để điều chỉnh mật độ lấy mẫu hoặc runtime. Ghi rõ kết quả đánh đổi trên cùng clip.
- Môi trường nghiệm thu là Mac local. Cloud GPU là phương án thử sau khi có số đo, còn hosting và deploy nằm ngoài MVP. Ghi lệnh chạy và kiểm thử thực tế vào README khi có ứng dụng.
