# Spec 003 · Caption ngoại hình và tra cứu hybrid

Trạng thái **đã triển khai và đang đánh giá pilot**. Tiêu chí dưới đây dùng để đánh giá và chọn cấu hình. [Báo cáo benchmark](../benchmark-hybrid.md) ghi kết quả và điều kiện đổi mặc định. [Spec 002](002-local-multi-camera-mvp.md) giữ hành vi thẻ và player của MVP.

## Mục tiêu

Giảm công việc Qwen phải làm mỗi lần tra cứu tiếng Việt, đồng thời giữ kết quả khớp một phần và bằng chứng tại đúng mốc. So BM25, dense và hybrid trên cùng dữ liệu và giải thích được mỗi mốc đi qua bước nào.

## Caption và bằng chứng

- Caption mới chỉ ghi đặc điểm nhìn rõ của người đang theo dõi và vật có quan hệ trực quan với họ, ví dụ áo đang mặc, kính đang đeo, túi đang mang và điện thoại đang cầm. Bỏ cảnh nền, đồ vật chỉ nằm gần người, chi tiết phỏng đoán và câu liệt kê vật vắng mặt như “không đội mũ”.
- Giữ mô tả tiếng Anh dạng mở. Thử một đặc điểm trên mỗi dòng dạng `wearing | blue jeans` hoặc `holding | smartphone`. Python đọc từng dòng và dùng trực tiếp làm chunk. JSON ngắn là phương án so sánh về độ ổn định và chất lượng. Nội dung của một quan sát vẫn gắn với một `evidence_id`.
- **Khớp** khi có bằng chứng cho cả vật, thuộc tính và quan hệ được yêu cầu. **Không khớp** khi có bằng chứng trực tiếp về đặc điểm trái mô tả của cùng đối tượng, ví dụ áo khoác xanh khi tìm áo khoác đỏ. **Chưa xác minh** khi thiếu thông tin hoặc bị che. Caption thiếu mũ dẫn tới chưa xác minh điều kiện về mũ.

## Hành vi tra cứu

- Lọc theo khu vực, camera, clip, giờ ghi và lần xử lý đã công bố. Tách câu tiếng Việt thành các điều kiện, giữ các từ bổ nghĩa cùng vật. Giữ cả nhãn tiếng Việt và điều kiện tiếng Anh chuẩn hóa để thử hai đường dense.
- Truy xuất ứng viên cho từng điều kiện và hợp theo `evidence_id`. Điểm BM25 hoặc cosine dùng để xếp ứng viên. Xác minh bằng quy tắc nếu đoạn trích đủ rõ. Chỉ đưa Qwen đọc caption gốc khi ngữ cảnh có thể giải quyết một điều kiện còn bỏ ngỏ. Điều kiện thiếu bằng chứng hoặc vượt ngân sách giữ trạng thái chưa xác minh.
- Tính phần trăm từ số điều kiện khớp tại cùng mốc, rồi chọn mốc tốt nhất của track theo spec 002. Nếu chỉ kiểm tra shortlist, trạng thái kết quả phải phản ánh phạm vi đã xác minh khi không tìm thấy thẻ.

Bản thử thủ công dùng BM25 theo đặc điểm, prompt `free_target` và khoảng cách tối thiểu 6 giây giữa hai caption cùng track. Mỗi caption vẫn mô tả ảnh tại chính mốc lấy mẫu. Dùng `FOOTAGE_CAPTION_INTERVAL=4` để đối chiếu độ bao phủ với cấu hình 004.

## Nghiệm thu pilot

| ID | Ca kiểm tra | Kết quả quan sát được |
| --- | --- | --- |
| CAP-01 | Crop có áo, túi đang mang, vật trên bàn và vùng bị che | Caption ghi thuộc tính nhìn rõ gắn với người. Vật trên bàn và thuộc tính suy đoán không đi vào chỉ mục. |
| CAP-02 | Sinh caption trên cùng nhóm crop với văn bản tự do, từng dòng và JSON ngắn | Có số đo độ bao phủ, số đặc điểm sai, tỷ lệ parse và thời gian. Định dạng được chọn tạo chunk bằng code, có đường xử lý khi đầu ra lỗi. |
| RET-01 | Chạy BM25, dense và hybrid trên caption nguyên vẹn và chunk | Báo cáo theo cùng tập dữ liệu, điều kiện và ngân sách. Ghi mốc đúng bị mất ở bước nào. |
| RET-02 | Dùng cùng cụm tiếng Anh trong chỉ mục và truy vấn tiếng Việt có màu, loại vật và quan hệ | So dense nhận điều kiện Việt với dense nhận điều kiện Anh. Nhánh BM25 dùng điều kiện tiếng Anh và biến thể từ khóa phù hợp. |
| RET-03 | Thử vật ở nền, đảo màu giữa hai vật, che khuất và hai đặc điểm rời mốc | Mốc bị che vẫn là chưa xác minh. Bằng chứng từ hai mốc hoặc hai người không tạo thẻ khớp đầy đủ. |
| RET-04 | Chạy ca rõ, ca cần nối ngữ cảnh và ca vượt ngân sách | Ca rõ được chấm bằng quy tắc. Lượt xác minh dùng đúng caption/mốc, có đoạn trích đối chiếu được. Số lượt gọi nằm trong ngân sách cấu hình. |
| RET-05 | Tìm mũ trắng với mũ đen có logo trắng, khăn trắng, mũ trắng cùng người và mũ trắng chỉ đang cầm | Màu phải gắn với chính mũ và đúng quan hệ. Mũ đen có logo trắng là không khớp. Chi tiết thuộc vật khác hoặc thiếu bằng chứng là chưa xác minh. Cả exhaustive và đường có truy xuất áp dụng quy tắc. |
| RET-06 | Tìm “bé gái mặc váy đỏ” khi caption mô tả người chung chung, người lớn, đối tượng khác hoặc mô tả trực tiếp người đang theo dõi | Điều kiện “bé gái” cần mô tả rõ đối tượng đang theo dõi tại chính mốc bằng chứng. Các trường hợp thiếu căn cứ giữ trạng thái chưa xác minh, kể cả khi Qwen chấm khớp. Nếu chỉ có váy đỏ được xác minh, thẻ chỉ tính điều kiện đó. |
| OBS-01 | Xem trace cho một lần tạo chỉ mục và một truy vấn | Có thể truy vết thời gian, đầu vào đã lọc, ứng viên mỗi nhánh, lý do loại, kết luận và số lượt gọi model. |

Khi kiểm tra CAP-01, xem caption thô trước khi tách facts. Ghi riêng trường hợp VLM nhắc vật nền đúng vị trí và trường hợp VLM gán sai quan hệ của vật với người. Đối chiếu thêm facts và thẻ để biết lỗi có tới chỉ mục hoặc kết quả hay không. Với RET-02, lần đo có `--debug-inputs` có thể lưu cặp điều kiện Việt–Anh thực tế và quyết định theo mốc để phân biệt lỗi tách câu với lỗi truy xuất hoặc xác minh.

[Kế hoạch pilot](../../.claude/plans/hybrid-search-pilot.md) mô tả ma trận thử nghiệm, giới hạn mặc định để bắt đầu và điều kiện chuyển đường tìm kiếm.
