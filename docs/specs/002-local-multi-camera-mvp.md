# Spec 002 · MVP tra soát nhiều camera trên Mac

## Mục tiêu và phạm vi

Người tra soát chưa biết camera nào có đoạn cần tìm. Họ có thể tìm người theo mô tả tiếng Việt trên các clip đã ghi trong một khu vực và mở đúng đoạn để đối chiếu. Demo chạy local trên Mac, dùng clip MEVA công khai nạp thủ công. Phạm vi truy vấn là ngoại hình, đặc điểm và đồ vật có thể quan sát ở một mốc. Truy vấn chuỗi hành động, nối danh tính qua camera, nhận diện khuôn mặt, nguồn trực tiếp và deploy nằm ngoài MVP.

## Luồng sử dụng

1. Người phụ trách chọn khu vực, camera và nạp clip. Có thể nhập giờ bắt đầu ghi kèm múi giờ đã xác minh để lọc theo giờ thực tế. Nếu thiếu, clip vẫn dùng được với thời gian tính từ đầu video. Kho hiển thị trạng thái đang xử lý, sẵn sàng hoặc lỗi.
2. Người tra soát chọn khu vực, nhập mô tả tự do và có thể thu hẹp phạm vi theo camera, clip hoặc khoảng giờ ghi đã biết. Nếu có clip chưa sẵn sàng hoặc thiếu giờ ghi cho bộ lọc đang dùng, giao diện báo phạm vi thực tế đã tra cứu.
3. Ứng dụng hiển thị các lần xuất hiện có ít nhất một đặc điểm khớp, theo thứ tự điểm giảm dần. Mỗi thẻ có ảnh xem trước, camera, mốc, tỷ lệ khớp và tóm tắt ngắn về đặc điểm khớp, trái với mô tả hoặc chưa xác minh. Khi mở thẻ, hộp chi tiết đưa player đến đúng mốc bằng chứng và hiển thị giải thích từng đặc điểm. Video tạm dừng tại mốc để người dùng chủ động bấm phát.
4. Điều hướng Tra cứu và Kho video nằm ở sidebar trái. Kho video hiển thị ảnh lấy từ từng clip đọc được. Thẻ kết quả hiển thị trọn ảnh bằng chứng, có khoảng nhìn xung quanh và đánh dấu người được chọn nếu lần xử lý lưu ảnh mới.
5. Hộp chi tiết ưu tiên player, sau đó là kết luận từng điều kiện, ảnh bằng chứng và các ảnh quan sát gốc cùng track. Chọn ảnh để tua hoặc dùng nút có ghi mốc cụ thể để mở phần video. Player liệt kê các khoảng theo dõi, vẽ khung người và hỗ trợ cận cảnh. Ảnh và khung bám chỉ thuộc đoạn liên tục chứa mốc bằng chứng. Khi mất dấu quá 500 ms, dừng khung và tách đoạn kể cả khi tracker dùng lại ID. Với clip được lập chỉ mục từ trước, người dùng có thể tạo dữ liệu tracking mới từ Kho video.
6. Trợ lý tra cứu nhận một câu tiếng Việt độc lập, có thể kèm khu vực, tên camera trong kho và ngày/giờ ghi. Phạm vi mặc định là mọi khu vực. Ứng dụng hiển thị phạm vi thực tế, lấy giao với bộ lọc thủ công và báo khi xung đột hoặc thiếu ngày đi kèm giờ.

### Trang giới thiệu và tra cứu trong vùng

Trang đầu cho phép vào thẳng Tra cứu hoặc Kho video. Câu mẫu chỉ điền vào form. Người tra cứu chọn một video có tracking từ camera cố định và vẽ vùng trên ảnh xem trước. Tìm kiếm xét vị trí tại mốc có bằng chứng ngoại hình. Vùng là điều kiện phạm vi, không cộng vào tỷ lệ khớp đặc điểm. Không suy ra hành vi đi vào vùng, thời gian lưu lại hoặc danh tính.

## Quy tắc khớp và xếp hạng

- Tách câu nhập thành các đặc điểm trực quan có thể kiểm tra, không giới hạn vào một danh mục thuộc tính cố định. Giữ các thành phần gắn với cùng một vật, ví dụ “mũ lưỡi trai trắng” là một điều kiện. Nếu không xác định được điều kiện trực quan hoặc gặp yêu cầu về chuỗi hành động, báo phạm vi hỗ trợ để người dùng sửa câu.
- Tại mỗi mốc, mỗi điều kiện có một trạng thái: khớp, trái với mô tả hoặc chưa xác minh. Quan sát rõ một đặc điểm khác có thể hỗ trợ trạng thái trái mô tả. Mô tả VLM bỏ qua một chi tiết chỉ hỗ trợ trạng thái chưa xác minh cho chi tiết đó.
- Điểm bằng số điều kiện khớp chia tổng số điều kiện, với trọng số bằng nhau. So thứ tự bằng tỷ lệ gốc và làm tròn chỉ khi hiển thị. Mọi đặc điểm tính điểm phải được hỗ trợ ở cùng mốc trên cùng track. Ví dụ, áo xuất hiện trước và túi xuất hiện sau chỉ có thể tạo thẻ khớp một phần nếu có bằng chứng tương ứng tại mốc được chọn.
- Mặc định đề xuất một thẻ cho mỗi track trong phạm vi clip/lần xử lý, chọn mốc có điểm cao nhất trong phạm vi lọc. Khi bằng điểm, ưu tiên ít điều kiện trái với mô tả hơn, rồi dùng thứ tự ổn định theo nguồn và mốc. Giữ kết quả khớp một phần dù có điều kiện trái mô tả. Hiển thị rỗng và nêu phạm vi đã xét nếu không có thẻ đủ điều kiện.
- Caption được tạo từ crop bbox. Khi tìm kiếm, nếu bbox khác phủ ít nhất 50% bbox mục tiêu tại cùng mốc, giữ trạng thái chưa xác minh; thiếu tracking không chứng minh crop sạch. Ưu tiên ảnh dễ kiểm tra hơn khi các mốc cùng điểm. Quy tắc hình học không bảo đảm đúng người.

## Tiêu chí nghiệm thu

| ID | Ca kiểm tra | Kết quả quan sát được |
| --- | --- | --- |
| MVP-01 | Nạp clip MEVA từ ít nhất hai camera cùng khu vực. Thử thêm một nguồn lỗi trong kiểm thử tích hợp | Clip hợp lệ phát được và có thể tra cứu khi sẵn sàng. Dòng clip hiển thị giai đoạn làm việc và phần trăm từ khi chờ tới khi công bố. Clip lỗi có thông báo và có thể thử lại. |
| MVP-02 | Tìm cả khu vực rồi lọc camera và một clip. Dùng fixture có track ID trùng giữa nguồn và có bộ lọc giờ ghi | Truy vấn khu vực có thể trả nhiều camera. Kết quả đã lọc đúng nguồn và phạm vi giờ. Nguồn chưa sẵn sàng hoặc thiếu giờ ghi khi lọc được báo rõ. |
| MVP-03 | Tìm một mô tả tiếng Việt có nhiều đặc điểm, dùng cách diễn đạt tương đương và đặc điểm ngoài danh mục ví dụ | Hệ thống tách điều kiện có thể kiểm tra và trả bằng chứng phù hợp qua luồng tìm kiếm. |
| MVP-04 | Fixture có ca khớp ba điều kiện, ca khớp hai và bị che, ca khớp hai và trái một điều kiện, ca khớp một điều kiện | Thẻ lần lượt hiển thị 100%, 67%, 67%, 33%. Hai thẻ 67% ghi rõ trạng thái khác nhau. Thẻ ít mâu thuẫn hơn đứng trước khi bằng điểm. |
| MVP-05 | Các điều kiện xuất hiện rời mốc trên cùng track hoặc thuộc hai người khác nhau | Điểm và thông tin trên thẻ chỉ dựa trên một mốc bằng chứng của một track. Không ghép các quan sát rời thành kết quả khớp đầy đủ. |
| MVP-06 | Bấm thẻ kết quả của từng camera trong luồng thử trên Mac | Player mở đúng clip và mốc. Người dùng thấy trạng thái từng điều kiện và có thể xem tiếp để đối chiếu. |
| MVP-07 | Chạy từ bước nạp clip tới tra cứu tiếng Việt và mở thẻ trên MEVA, xem trực tiếp một số kết quả | Demo tái lập được. Ghi thời gian lập chỉ mục, thời gian tìm và lỗi quan sát được. Không cần bộ nhãn video thủ công hay một ngưỡng recall để kết thúc MVP. |
| MVP-08 | Mở kết quả có nhiều quan sát, chọn frame khác và bật zoom. Mở Kho video và thử cả clip đã lập chỉ mục trước thay đổi | Ảnh thẻ hiển thị đủ khung. Mỗi frame trong chi tiết thuộc đúng track và mở đúng mốc. Khung và cận cảnh bám cùng người khi phát. Kho có ảnh xem trước và clip cũ có thể được xử lý lại để bổ sung track. |
| MVP-09 | Tìm mọi khu vực rồi nhập tên camera và “hôm qua, từ 9h đến 10h” trong một câu. Thử xung đột với bộ lọc và giờ thiếu ngày. | Kết quả và phạm vi áp dụng hiển thị đúng. Tên hiển thị camera, mã camera, tên khu vực và tên tệp clip được đối chiếu với kho. Các nguồn trong cùng danh sách phân tách bằng dấu phẩy, “và” hoặc “hoặc” được tìm chung. Các cụm lọc riêng và bộ lọc thủ công thu hẹp phạm vi theo giao tập clip. Tên nguồn được bỏ khỏi phần điều kiện ngoại hình. Địa điểm chưa xác định, xung đột phạm vi hoặc thời gian không xác định có thông báo cụ thể và dừng tra cứu. |
| MVP-10 | Mở bằng chứng khi có track khác liền kề và khi tracker dùng lại ID sau khoảng trống. | Video nằm trước ảnh lớn. Nút có mốc mở đúng vị trí. Dải ảnh và khung người chỉ dùng đoạn liên tục chứa mốc bằng chứng, không nối qua khoảng mất dấu. Các ảnh ngữ cảnh có nhãn riêng. Điều kiện và điểm giữ nguyên theo quan sát ban đầu. |
| MVP-11 | Mở bộ lọc trên desktop và điện thoại, chọn camera, ngày và giờ, rồi gửi câu tìm. Thử khoảng giờ đảo hoặc bỏ phần ngày. | Người dùng thấy tên camera cùng mã, chọn được ngày giờ và biết múi giờ đang áp dụng. Ô nhập và nút có khoảng cách rõ khi focus. Khoảng lọc không hợp lệ được báo trước khi gửi. App dùng phương pháp từ cấu hình máy chủ và hiển thị phần trăm tra cứu theo mốc xử lý. |
| MVP-12 | Crop chứa người khác, có và không có tracking | Mốc overlap lớn không tính match; mốc overlap nhỏ vẫn được xét, thiếu metadata không tự loại. Kiểm tra đúng ảnh và thời điểm; không khẳng định VLM luôn phân biệt đúng người. |

[Spec 001](001-search-by-appearance.md) giữ các ca đối chứng cho khớp đầy đủ, thiếu bằng chứng và phạm vi nguồn. [Bàn giao UI/UX](002-local-multi-camera-ux.md) mô tả tương tác và trạng thái chi tiết. [Kế hoạch triển khai](../../.claude/plans/local-multi-camera-mvp.md) nêu cách kiểm tra từng bước.

[Spec 003](003-caption-and-hybrid-search.md) mô tả hành vi và tiêu chí của đợt thử caption và hybrid search.

### Nghiệm thu bổ sung cho vùng và dòng thời gian

| ID | Ca kiểm tra | Kỳ vọng |
| --- | --- | --- |
| HOME-01 | Vào trang chủ, di chuột, đi tới Tra cứu, Kho video và trở về | Camera phản hồi theo hai trục. Nút mẫu điền câu và chỉ chọn đúng clip nếu có. Không tự gửi truy vấn. Quay lại bằng nút tra cứu thường giữ câu đã nhập. |
| HOME-02 | Giảm chuyển động, bàn phím và màn hình hẹp | Không phụ thuộc hover. Không cuộn ngang toàn trang. Không chạy hoạt họa ở trang bị ẩn. |
| ROI-01 | Kéo ngược, đổi chiều rộng và kiểm tra điểm trên biên | Đúng tọa độ theo phần ảnh thật. Lấy giữa cạnh dưới khung người kể cả trên biên. |
| ROI-02 | Thiếu mẫu đúng mốc, bị che, hai quan sát rời hoặc hai người | Không ghép đặc điểm. Không bù vị trí từ mẫu khác. Đếm riêng quan sát thiếu tọa độ. |
| ROI-03 | Đổi clip, đổi run, gửi nhiều nguồn hoặc vùng không hợp lệ | Xóa vùng không còn phù hợp. Từ chối yêu cầu sai. Bỏ vùng khôi phục tìm thường. |
| ROI-04 | Có ứng viên mạnh ở ngoài vùng, giới hạn danh sách ngắn | Chỉ lấy ứng viên trong vùng trước khi xếp hạng cho cả bốn phương pháp. |
| UX-01 | Sửa bộ lọc, gặp kết quả rỗng và bấm tìm lại toàn cảnh | Giữ phạm vi lượt cũ có nhãn. Chỉ nới vùng theo thao tác người dùng. |
| UX-02 | Mở hai thẻ, xem ảnh khác cùng track, bật zoom và đóng | Video đến đúng nguồn và mốc của thẻ đã chọn. Giữ lý do khớp mốc gốc và ghi rõ ảnh ngữ cảnh. |
| TIME-01 | Trên màn hình hẹp, chọn lần lượt hai mốc sát nhau rồi tăng độ rộng | Từng lựa chọn mở đúng thẻ. Các mốc vẫn hiện đủ khi tách cụm. |
