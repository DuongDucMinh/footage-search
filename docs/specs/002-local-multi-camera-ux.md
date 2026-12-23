# Bàn giao UI/UX · MVP tra soát nhiều camera trên Mac

Bản thiết kế đã được PM duyệt để Developer triển khai. [Spec 002](002-local-multi-camera-mvp.md) giữ hành vi và tiêu chí nghiệm thu. [Kiến trúc](../architecture.md#hợp-đồng-cho-mvp-local) giữ hợp đồng dữ liệu nghiệp vụ. Tên trường và đường dẫn API bên dưới minh họa cách đáp ứng giao diện.

## Bố cục và hành trình

Mở ứng dụng ở trang giới thiệu với linh vật camera theo con trỏ. Đường dẫn `#tra-cuu` và `#kho-video` bỏ qua trang này. Bấm biểu tượng thương hiệu để quay lại. Hai mục điều hướng là **Tra cứu** và **Kho video**. Khi ứng dụng chưa có clip, Tra cứu đưa người dùng sang Kho video để nạp. Dùng một hệ kiểu cho form, bảng và thẻ. Giao diện nền sáng trung tính, văn bản sẫm, xanh đậm cho nút chính và liên kết. Ảnh xem trước lấy từ chính mốc bằng chứng. Dùng mặt video tối để phân biệt khung phát với vùng thông tin.

```text
Tra cứu video                               Tra cứu | Kho video
Mô tả ngoại hình
[ Áo khoác kẻ sọc, mũ lưỡi trai trắng, cầm túi giấy             ]
Khu vực [ Khu trường học ▾ ]  Camera [ Tất cả ▾ ]  Clip [ Tất cả ▾ ]
[ Lọc theo giờ ghi ▸ ]                                         [ Tìm ]

Kết quả · 4 lần xuất hiện           Đã tra cứu 3 clip từ 2 camera
[Ảnh] 100% · 3/3 khớp    [Ảnh] 67% · 2/3 khớp     [Ảnh] 67% · 2/3 khớp
      G639 · 01:12            G336 · 00:47             G336 · 02:05
      Áo sọc, mũ, túi         Áo sọc, mũ               Mũ, túi
                              Chưa xác minh · Túi      Không khớp · Áo sọc
[Ảnh] 33% · 1/3 khớp
      G639 · 02:21
      Mũ · Chưa xác minh 2 đặc điểm
```

```text
Kho video                                                   [ Nạp clip ]
Tên clip                     Khu vực        Camera  Giờ ghi   Trạng thái
G639_01.mp4                  Khu trường học G639    14:25     Sẵn sàng
G336_01.mp4                  Khu trường học G336    —         Đang xử lý
G336_02.avi                  Khu trường học G336    —         Lỗi · [ Thử lại ]
```

Tên nguồn và số liệu trên wireframe là dữ liệu minh họa.

### Nạp clip và tìm

1. **Nạp clip** mở form trong Kho video. Chọn một tệp, khu vực và mã camera. Tên hiển thị camera được lưu theo cặp khu vực và mã, dùng chung cho các clip cùng nguồn. Nếu khai báo giờ bắt đầu, người dùng nhập kèm múi giờ hoặc độ lệch UTC. Dùng tên tệp làm gợi ý tên clip. Khi gửi thất bại, giữ các giá trị còn có thể phục hồi và hiển thị lỗi cạnh trường hoặc thao tác liên quan.
2. Khi tải tệp, thanh tiến độ theo số byte trình duyệt đã gửi. Khi nhận tệp thành công, dòng clip theo dõi trạng thái chờ, chuẩn hóa, phân tích và lập chỉ mục. Thanh xử lý đi từ 0% khi chờ đến 100% khi clip sẵn sàng. Trong giai đoạn phân tích, thanh cập nhật theo tỷ lệ khung hình đã quét khi có tổng số khung hình. Phần trăm dựa trên các mốc công việc, không dự báo thời gian còn lại. **Sẵn sàng** khi lần xử lý đã được công bố. Clip lỗi hiện lý do có thể hành động và nút **Thử lại**. Chỉ yêu cầu chọn lại tệp khi tệp nguồn không còn. Nếu đang xử lý lại một clip đã công bố, dòng kho có thể hiện **Sẵn sàng · Đang xử lý lại** để phản ánh clip vẫn dùng được.
3. Ở Tra cứu, nhập yêu cầu và mở **Bộ lọc thủ công** cạnh nút gửi khi cần giới hạn phạm vi. Nhóm nguồn tìm kiếm và nút mở bộ lọc thu gọn theo nội dung; trên màn hình hẹp các thao tác xuống dòng. Nhóm **Nguồn video** gồm khu vực, camera và clip, mặc định chọn tất cả. Clip phụ thuộc vào khu vực và camera. Đổi khu vực hoặc camera bỏ lựa chọn con đã hết hiệu lực. Nhóm **Giờ ghi** có hai mốc **Từ** và **Đến**, dùng điều khiển ngày và giờ của trình duyệt cùng một lựa chọn múi giờ. Nếu người dùng mở Tra cứu từ dòng clip sẵn sàng, điền sẵn bộ lọc nguồn cho clip đó.
4. Chọn **Gửi yêu cầu** để gửi mô tả và bộ lọc. Thanh tra cứu hiện phần trăm và bước đang chạy, cập nhật theo giai đoạn máy chủ và các lô xác minh có giới hạn. Khi nhận kết quả, thay thanh tiến độ bằng số lần xuất hiện và thời gian máy chủ nếu có. Luôn hiện **Điều kiện AI đã hiểu** và **Phạm vi** trên các thẻ. Với hơn ba camera, hiển thị số camera. Mở **Quá trình tìm kiếm** để xem từng nguồn, mốc cuối có dữ liệu đã công bố để tra cứu, các bước thu hẹp kết quả và biểu đồ thời gian tra cứu. Cảnh báo thiếu dữ liệu vẫn hiện khi thu gọn. Kể cả khi rỗng, nêu rõ đặc điểm đã tách hoặc cho biết vì sao chưa tách được. Tách số liệu theo nguồn, chỉ hiện thời gian từng bước nếu máy chủ có đo. Giữ nội dung nhập khi mở/đóng bằng chứng, lỗi tải hoặc qua Kho video rồi trở lại. Khi sửa truy vấn/bộ lọc mà chưa tìm lại, giữ ngữ cảnh danh sách trước và đánh dấu **Kết quả của lần tìm trước** cùng phạm vi đã dùng. Bỏ qua phản hồi từ request cũ sau khi có request mới.

### Khoanh vùng và xem kết quả

- Mở **Khoanh vùng trên video**, chọn ảnh để giới hạn vào đúng một video đã nạp có dữ liệu bám vết. Kéo hình chữ nhật theo hai chiều hoặc di chuyển bằng phím mũi tên, giữ Shift để bước xa hơn và bấm Enter tại hai góc. Esc hủy nét đang vẽ. Đổi nguồn xóa vùng cũ.
- Hiện nhãn nguồn, giờ, số quan sát trong vùng và các điều kiện đã hiểu. **Quá trình tìm kiếm** cho biết số liệu từng bước khi API có trả về. Khi mọi kết quả đều khớp đủ, ẩn bộ lọc độ khớp. Giữ thứ tự xếp hạng khi chuyển giữa **Tất cả**, **Khớp đủ** và **Cần kiểm tra**. Khi rỗng, **Tìm lại toàn cảnh** chỉ bỏ vùng rồi gửi lại trên cùng nguồn.
- **Dòng thời gian theo video** và **Quá trình tìm kiếm** mặc định đóng sau mỗi truy vấn mới. Mở dòng thời gian để xem các kết quả sau lọc. Các mốc quá gần được gom thành một nút. Mỗi lựa chọn cho biết thời gian, thứ tự và số điều kiện khớp. Không đặt các nguồn thiếu giờ ghi trên một trục giờ chung.
- Với truy vấn áo đen trong vùng, mô tả áo sẫm và ảnh cắt có vùng thân trên tối gần trung tính có thể tạo thẻ **Cần kiểm tra ảnh** nếu ít chồng lấn. Áo vẫn ở trạng thái **Chưa xác minh**. Không cộng điểm khớp cho thẻ, không suy ra màu quần và giữ quy tắc lấy bằng chứng tại cùng mốc.

### Thẻ kết quả và mở bằng chứng

- Đọc hàng từ trái sang phải rồi xuống hàng, hoặc từ trên xuống dưới trên màn hình hẹp. Giữ thứ tự từ API. Tiêu đề danh sách đếm **lần xuất hiện**. Mỗi thẻ có một nút mở, truy cập được bằng bàn phím, với tên như **Mở đoạn camera G336 tại 00:47**. Không lặp thêm nút mở bên trong thẻ.
- Trên mỗi thẻ, khu vực/camera và nhãn nguồn nằm ở hàng đầu; điểm **67% · 2/3 khớp** luôn nằm ở hàng tiếp theo, rồi đến các nhóm điều kiện. Tên dài được xuống dòng trong thẻ. Ưu tiên ảnh bằng chứng và mốc tính từ đầu clip. Dùng giờ ghi như thông tin bổ sung khi có múi giờ xác minh. Dùng các nhóm chữ **Khớp**, **Không khớp**, **Chưa xác minh** khi có dữ liệu tương ứng. Giữ nội dung ngắn với một dòng hoặc hai dòng mỗi nhóm. Nếu cần rút gọn, hiện thêm số điều kiện còn lại. Nếu ảnh xem trước lỗi, giữ nút mở và thông tin bằng chữ.
- Mở thẻ bằng dialog. Thứ tự đọc bên trong là camera/clip, mốc bằng chứng, player, rồi bảng **Đặc điểm | Kết luận | Bằng chứng**. Bảng liệt kê mọi điều kiện. Khi biết lý do, ghi như “Phần tay bị che” hoặc “Áo trơn”. Nếu mô tả lưu trong chỉ mục chỉ bỏ qua một đặc điểm, dùng **Chưa xác minh**. Giải thích điểm một lần trong chi tiết, ví dụ **2 trong 3 đặc điểm có bằng chứng tại 00:47**.
- Từ 1024 px, mở trình phát bên phải danh sách. Phía dưới video là bảng kết luận và dải ảnh bằng chứng. Ở màn hình hẹp, dùng hộp thoại toàn chiều rộng khả dụng. Nút **Xem mốc … trong video** cuộn đến player và tua đến ảnh đang chọn. Nút khoảng theo dõi mở đầu đoạn liên tục chứa mốc bằng chứng. Dải ảnh và khung video dừng tại ranh giới đoạn đó. Giữ player tạm dừng khi tua và báo đã mở đúng mốc sau khi seek hoàn tất. Bảng kết luận luôn theo mốc của thẻ gốc. Player nhận media với HTTP byte range. [Sự kiện seeked](https://developer.mozilla.org/en-US/docs/Web/API/HTMLMediaElement/seeked_event) · [HTTP range requests](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Range_requests)
- Nếu media lỗi, vẫn giữ nguồn, mốc, ảnh và kết luận. **Tải lại video** thử đúng clip và offset cũ. Với mốc ngoài timeline, báo lỗi bằng chứng và cho quay lại danh sách. Khi đóng, dừng phát và hủy tác vụ media còn chạy. Sự kiện tải trễ của clip trước không được đổi mốc hay thông báo của clip đang mở.

## Trạng thái và nội dung giao diện

| Tình huống | Nội dung hiển thị và hành động |
| --- | --- |
| Kho rỗng | **Chưa có clip để tra cứu.** Liên kết **Nạp clip** mở form trong Kho video. |
| Đang tìm | Nút hiện biểu tượng chờ và nhãn **Đang tìm…** cho truy vấn đang gửi. Vùng kết quả có thanh chờ và dòng **Đang tra cứu** kèm phạm vi. Form vẫn cho sửa và gửi truy vấn mới. Chỉ phản hồi của lượt tìm mới nhất được phép kết thúc trạng thái chờ. |
| Có kết quả, mọi clip đã xét | **4 lần xuất hiện · Đã tra cứu 3 clip từ 2 camera**. Danh sách theo hạng. |
| Có kết quả, có clip bị bỏ qua hoặc được phân tích một phần | Giữ thẻ hiện có. Ví dụ **Đã tra cứu 2/4 clip. Một clip đang xử lý, một clip thiếu giờ ghi.** Nêu số clip phân tích một phần nếu API báo. Liên kết đến Kho video nếu người dùng cần kiểm tra các clip. |
| Không có thẻ, có quan sát chưa đủ | **Chưa tìm được kết quả có bằng chứng trong phạm vi đã tra cứu.** Nếu API xác định được, nêu phạm vi còn thiếu hoặc đặc điểm chưa xác minh. |
| Không có thẻ trong phạm vi đã xử lý | **Không tìm thấy trong 3 clip đã tra cứu.** Giữ truy vấn và cho sửa tiêu chí. |
| Phạm vi không có nguồn sẵn sàng hoặc không có clip trong giờ đã chọn | Nêu lý do cụ thể, ví dụ **Hai clip của camera này vẫn đang xử lý** hoặc **Không có clip trong khoảng giờ đã chọn**. Cho về Kho video hoặc bỏ bộ lọc phù hợp. |
| Truy vấn ngoài phạm vi | Nêu phần chưa hỗ trợ và cho sửa mô tả. Ví dụ **Hãy mô tả đặc điểm nhìn thấy tại một thời điểm, chẳng hạn màu áo hoặc đồ vật đang cầm.** |
| Tra cứu hoặc player lỗi | Hiện lỗi cùng thao tác **Thử tìm lại** hoặc **Tải lại video**. Giữ ngữ cảnh của lần thao tác bị lỗi. |

## Bàn phím và kích thước cửa sổ

- Nhãn hiển thị cho trường, nút và trạng thái. Có focus rõ ràng và thông báo kết quả/lỗi phù hợp cho công nghệ hỗ trợ. Trạng thái luôn có chữ. Giữ thứ tự Tab theo luồng form, bộ lọc, nút Tìm và thẻ. Khi có lỗi nhập, đưa focus đến trường lỗi đầu tiên. Khi tìm xong, giữ focus tại vùng thao tác đang dùng và thông báo số thẻ bằng live region.
- Nên dùng dialog native cho chi tiết. Đưa focus vào tiêu đề dialog hoặc nút **Đóng** lúc mở, giữ Tab trong dialog khi mở dạng modal, hỗ trợ `Esc`, và trả focus về nút thẻ đã mở. Nếu thẻ đã mất sau cập nhật danh sách, trả focus về tiêu đề **Kết quả**. Với lỗi video, nút tải lại nằm sau thông báo và giữ vị trí focus ổn định. [WAI-ARIA APG · Modal Dialog](https://www.w3.org/WAI/ARIA/apg/patterns/dialog-modal/)
- Trên cửa sổ Mac rộng, form và danh sách dùng cùng lề. Thẻ có thể chia hai hoặc ba cột tùy chiều rộng để ảnh và văn bản vẫn đọc được. Ở 768 px thử hai cột hoặc một nếu tên nguồn dài. Ở 390 px dùng một cột, bộ lọc xuống dòng, dialog gần toàn màn hình với nút đóng thấy được và cuộn bên trong. Trong Kho video, chuyển mỗi dòng thành nhóm tên clip, nguồn, giờ và trạng thái khi bảng không còn đủ chỗ. Kiểm tra tên tệp dài, mức zoom 200% và điều khiển video không gây cuộn ngang cả trang.

## Dữ liệu Developer cần thống nhất

| Dữ liệu | Yêu cầu để giao diện diễn đạt đúng |
| --- | --- |
| Kho và nạp clip | ID và tên hiển thị khu vực/camera/clip, thời lượng, giờ ghi và múi giờ nếu có, trạng thái khả dụng để tìm, trạng thái job mới nhất, lỗi có thể thử lại. Nếu có lần cũ sẵn sàng trong lúc chạy lại, trả trạng thái khả dụng riêng với job. |
| Phạm vi tra cứu | Trả phạm vi đã áp dụng cùng số clip đã xét và số clip bị loại theo lý do, tối thiểu là đang xử lý/chưa sẵn sàng và thiếu giờ ghi khi dùng bộ lọc giờ. Trả cờ coverage một phần và lý do thiếu bằng chứng nếu backend biết. Cho biết rõ phản hồi ngoài phạm vi truy vấn để hiển thị khác trạng thái rỗng. |
| Thẻ và bằng chứng | ID thẻ ổn định từ khóa track có scope, source labels, `evidence_id`, `offset_ms`, đường dẫn media và thumbnail qua HTTP, giờ ghi tại mốc nếu biết, `matched_count`, `condition_count` và danh sách kết luận từng điều kiện. Mỗi lý do tùy chọn dẫn về cùng ảnh/mốc. API trả thứ tự đã xếp. |
| Truy vấn bất đồng bộ | UI gắn một ID lượt tìm và chỉ áp dụng phản hồi chính xác cho lượt đó. Backend có thể trả lại bộ lọc được áp dụng để hiển thị phạm vi trong lúc form đã được chỉnh sửa. |

Ví dụ một thẻ từ dữ liệu giả lập.

```json
{
  "clip_id": "clip-b", "run_id": "run-1", "track_id": "17",
  "camera_label": "G336", "clip_label": "G336_01.mp4",
  "evidence_id": "e47", "offset_ms": 47000,
  "media_url": "/media/clips/clip-b", "thumbnail_url": "/media/evidence/e47",
  "matched_count": 2, "condition_count": 3,
  "conditions": [
    {"label": "Áo khoác kẻ sọc", "status": "match"},
    {"label": "Mũ lưỡi trai trắng", "status": "match"},
    {"label": "Cầm túi giấy", "status": "unknown", "reason": "Phần tay bị che"}
  ]
}
```

## Kiểm chứng khi có bản chạy

| Tiêu chí | Bước kiểm tra giao diện |
| --- | --- |
| MVP-01 | Nạp clip từ hai camera cùng khu vực. Thử một tệp lỗi. Quan sát thay đổi trạng thái, thử lại và xác nhận clip sẵn sàng có thể tìm. |
| MVP-02 | Tìm cả khu vực rồi lọc camera, clip và giờ có múi giờ. Giữ kết quả đang có khi coverage thiếu. Thử đổi bộ lọc và gửi tìm khi request trước còn chạy. Khi mở bộ lọc, kiểm tra tiêu đề nhóm, nhãn trường, khoảng cách giữa các ô và focus bàn phím. Kiểm tra ở 1440, 1024, 768 và 390 px để các trường xuống dòng theo chiều rộng và trang không bị cuộn ngang. |
| MVP-03 | Thử câu tiếng Việt với điều kiện ngoài ví dụ. Kiểm tra lý giải theo điều kiện. Nhập một chuỗi hành động để quan sát trạng thái ngoài phạm vi. |
| MVP-04 / MVP-05 | Fixture 100%, 67% chưa xác minh, 67% trái mô tả, 33%. So thứ tự thẻ, đối chiếu từng lý do và kiểm tra điều kiện ở mốc rời không cộng vào cùng một thẻ. |
| MVP-06 | Mở từng camera qua bàn phím. Xác nhận clip và `currentTime` tại mốc sau seek, kiểm tra ảnh bằng chứng, video tải chậm, thử lại và trả focus về thẻ. Thử hai thẻ liên tiếp từ hai clip dùng trùng ID track. |
| MVP-07 | Từ Kho video đi hết luồng trên Mac. Kiểm tra cửa sổ 1440, 1024 và 390 px, zoom 200%, tên nguồn dài và lượt thử thật trên MEVA theo kế hoạch. |

## Quyết định PM đã duyệt

- Dùng dialog tại chỗ trên laptop và modal trên màn hình hẹp để người dùng quay lại đúng vị trí danh sách. Đưa video đến mốc và giữ tạm dừng để người dùng chủ động phát.
- Dùng một thẻ mỗi track và nhãn **lần xuất hiện**, theo mặc định đề xuất trong Spec 002. Làm tròn điểm để hiển thị và giữ phân số `2/3` cạnh phần trăm để dễ giải thích.
- Giữ metadata giờ ghi là tùy chọn và luôn hiển thị offset theo clip.

Đã đối chiếu bản bàn giao với spec, kiến trúc và vai trò UI/UX. Wireframe là bản chữ. Kiểm tra browser, video MEVA và hành vi API sẽ thực hiện trên bản triển khai. [Kế hoạch MVP](../../.claude/plans/local-multi-camera-mvp.md)
