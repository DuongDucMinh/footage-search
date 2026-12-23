# Demo nhóm 3 · Từ mô tả đến mốc video trong vùng

**Kiểm tra ngày 23/12/2026 trên Mac**, bản làm việc từ `e25a8a3`. P0 gồm trang giới thiệu, tra cứu trong vùng và xem bằng chứng. Hạng mục P1 được chọn là nhóm các mốc sát nhau trên dòng thời gian. Ghim để so sánh hai thẻ nằm ngoài đợt này.

## Kịch bản 90 giây

1. **0–10 giây** · Mở [trang giới thiệu](http://127.0.0.1:8765/), rê chuột qua camera rồi đến **Thử với áo trắng**. Nút mẫu điền câu, chưa gửi yêu cầu. Nếu thiếu clip, chọn video đã xử lý từ kho. [Cách khởi động demo](live-startup.md).
2. **10–30 giây** · Xác nhận M004, `MOT17-04.mp4`, không lọc giờ. Gửi “Người mặc áo trắng” trên toàn cảnh. Nên chạy thử một lượt trước khi thuyết trình để model được nạp.
3. **30–50 giây** · Trở lại ảnh toàn cảnh. Kéo hình chữ nhật từ phía dưới ô tô trắng tới sát góc phải dưới, bao quanh hai cọc tiêu. Gửi lại cùng câu. Xem **Quá trình tìm kiếm** để đối chiếu số quan sát trong vùng và số thẻ cần xem. Vùng vẽ bằng tay có thể cho số đếm khác.
4. **50–75 giây** · Chọn mốc 6 giây rồi 23 giây. Chỉ ra khung người, vùng tìm và chấm vàng ở giữa cạnh dưới khung. Ở giây 6 có áo sơ mi trắng bên trong áo vest sẫm. Bật **Zoom theo người** để đối chiếu. Kết luận trên thẻ gắn với quan sát gốc.
5. **75–90 giây** · Khoanh một ô rất nhỏ sát góc trái trên. Khi không có quan sát, bấm **Tìm lại toàn cảnh**. Nhấn mạnh việc giới hạn chú ý theo không gian và gắn đặc điểm với cùng đối tượng tại cùng thời điểm. Đây là liên hệ thiết kế với môn học. Nhóm chưa đo hoạt động thần kinh.

## Kết quả trên video đã lập chỉ mục

Dùng bản sao tạm của kho local, worker tắt, Qwen qua SSH tunnel của nhóm, câu tiếng Việt qua `POST /api/search` với `interpret=true`, BM25 mặc định. Không lập chỉ mục lại. Tọa độ chuẩn hóa theo chiều rộng và chiều cao ảnh, gốc trên trái.

| Phạm vi M004 | Quan sát đủ điều kiện vị trí trước truy xuất | Thẻ kết quả | Thời gian máy chủ trong một lượt |
| --- | ---: | ---: | ---: |
| Toàn cảnh, lượt đầu | 152 | 25 | 15.896 ms |
| Gần cọc tiêu, x 0,65–0,93 và y 0,51–0,92 | 13 | 2 | 275 ms |
| Góc trái trên, mỗi trục 0–0,03 | 0 | 0 | 290 ms |

Trong lượt gần cọc tiêu, 139 quan sát nằm ngoài vùng và 0 quan sát thiếu tọa độ. Hai thẻ có mốc 6 và 23 giây. Mở trực tiếp trên giao diện bằng cách kéo ngược, kiểm tra video đã dừng tại đúng hai mốc và Zoom. Khi bấm tìm lại toàn cảnh từ vùng trống, giao diện giữ M004 và trả 25 thẻ. Sau khi kiểm tra, đã đóng tunnel, dừng máy chủ kho tạm và xác nhận VM ở trạng thái `TERMINATED`.

**Cách nói khi bảo vệ.** “Trong ví dụ M004, chỉ thêm thông tin vị trí đã thu hẹp danh sách từ 25 thẻ xuống 2 thẻ. Người trực có thể mở từng mốc để kiểm tra.” Mỗi thẻ thuộc một track trong nguồn và lần xử lý tương ứng. Cùng người có thể bị tách track. Chưa có tập nhãn đầy đủ để tính recall, số người hoặc mức tăng độ chính xác. Các lượt khác trạng thái nạp model, không dùng chênh lệch thời gian để suy ra hệ số tăng tốc. Số liệu 20 và 3 của bản thử từ khóa cũ sử dụng đơn vị khác.

## Kiểm thử và giới hạn

| Phạm vi | Đã kiểm tra |
| --- | --- |
| HOME-01/02 | Điều hướng từ trang đầu và quay lại, giữ câu đang nhập, có và thiếu clip mẫu. Camera theo con trỏ, trạng thái gợi ý khi trỏ nút, chế độ giảm chuyển động. Trang đầu có ảnh chụp Chrome ở 320, 375, 390, 768, 820, 1024, 1366 và 1440 px. |
| ROI-01–04 | Kiểm thử API cho 4 chế độ truy xuất, cạnh vùng, khung lấn vùng, mẫu lệch thời gian, tọa độ thiếu hoặc xung đột, che khuất, vùng sai, nguồn hỗn hợp và đổi phiên bản trước hoặc trong khi phân tích. |
| UX-01/02 | Dùng [kho thử](workflow.md#kiểm-tra-giao-diện-với-kho-thử) và câu “áo sọc, mũ trắng, túi giấy”. Kiểm tra 4 thẻ có tỷ lệ 100%, 67%, 67%, 33%, phân biệt trái với chưa xác minh. Vẽ bằng bàn phím, đổi clip, đóng bằng Esc và trả focus. Đo chiều rộng trang tra cứu ở 390, 768, 1024, 1366 và 1440 px. |
| TIME-01 | Ở 390 px, chọn bằng Enter hai mốc G336 cách nhau nửa giây trong cùng cụm, kiểm tra nguồn media và thời gian dừng 1,3 và 1,8 giây. Ở 1366 px hai nút tách riêng. Đổi sang G639 có cùng ID track và kiểm tra nguồn khác tại 1,1 giây. |
| Hồi quy | Chạy `.venv/bin/python -m pytest -q` đạt 368/368. Kiểm tra cú pháp mọi tệp JS bằng `node --check`. Kiểm tra khởi động trình duyệt của launcher qua mock, không khởi động toàn bộ dịch vụ live. |

Mốc G639 ở 2,1 và 3,2 giây trong fixture có cùng track nhưng cách nhau hơn 500 ms. Trong lần thử đầu, dải ảnh hiển thị cả hai. Sau sửa, mở 3,2 giây chỉ hiện ảnh và khoảng theo dõi 3,2 giây. Hai track của M004 trong bản thử đều có một đoạn liên tục. Kho giả lập từng ghi chữ vào tệp nguồn khiến ảnh của clip đang chờ trả 404. Đã tái hiện bằng test MVP-08, thay bằng video giả hợp lệ và xác nhận đủ năm ảnh kho trên trình duyệt.

Bản dùng Qwen được thử trước khi ghép TIME-01 và hoàn thiện cách hiện đoạn liên tục. Lần cuối kiểm tra tích hợp hai phần này trên kho giả lập. Chưa kiểm tra thu webcam thật, thiết bị cảm ứng vật lý, Windows, Linux hoặc toàn bộ số mốc đúng bị loại. Giữ slide và báo cáo hiện có để nhóm cập nhật riêng.

### Đánh giá giao diện

`GATE: OPEN 10` sau ba vòng của công cụ design-taste-frontend. Không miễn trừ tiêu chí nào. 10 mục còn mở được nhóm như sau.

- Hai mục về ba kiểu nút ở thanh điều hướng, bộ lọc và nút gửi.
- Hai mục về lớp hiệu ứng vào trang và hiệu ứng tương tác theo thư viện mẫu. Trang dùng SVG và CSS riêng, cập nhật hướng nhìn qua sự kiện con trỏ.
- Sáu mục về lưới và bố cục. Vùng chính bắt đầu sau thanh điều hướng, chiều cao riêng ngắn hơn một màn hình, header nằm trong main, hai quy tắc về lề và phần bọc nội dung, hai cột căn giữa theo chiều dọc. Ở 1440 × 900, thanh điều hướng cao 99 px và phần còn lại cao 801 px.

Công cụ còn nhắc về hai nhãn cùng dẫn đến Tra cứu, nút gửi bị vô hiệu khi thiếu đầu vào, căn lề nhãn, liên kết bỏ qua điều hướng, metadata khi chia sẻ và endpoint live chưa cấu hình ở kho thử. Trang dành cho demo nội bộ. Không có ảnh ngoài, tài khoản, logo hoặc mã lấy từ VNAI. Kiểm tra bố cục và thao tác tách riêng với điểm đánh giá theo mẫu giao diện.
