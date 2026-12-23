# Kế hoạch demo nhóm 3 · Từ mô tả đến đúng đoạn video

**Đề xuất ngày 23/12/2026 cho buổi bảo vệ 24/12.** Mốc mã nguồn khảo sát `e25a8a3`. Đã triển khai P0 và chọn TIME-01 cho P1. Xem [kết quả thử M004 và hướng dẫn demo](../../docs/demo-region.md). Các mốc giờ dưới đây là dự kiến ban đầu.

## Quyết định sản phẩm

Người trực nhớ **áo trắng và vị trí cạnh cọc tiêu**, nhưng quên giờ. Trong 90 giây, nhóm cần trình diễn được ba thao tác liên tiếp. Người xem nhận ra cách sử dụng từ trang đầu, tự khoanh một vùng trên cảnh thật, rồi kiểm tra hệ thống đã gắn đặc điểm với đúng người ở đúng mốc hay chưa.

| Ưu tiên | Người dùng nhận được gì | Giới hạn |
| --- | --- | --- |
| P0 · Trang mở đầu | Linh vật camera nhìn theo chuột. Khung lấy nét minh họa cách thu hẹp phạm vi. Một lần bấm đi thẳng tới tra cứu. | Một màn hình chính. Không có đoạn mở đầu bắt buộc hay đăng nhập mới. |
| P0 · Khoanh vùng | Chọn ảnh của một clip, vẽ một hình chữ nhật, tìm tiếng Việt trong vùng, xóa vùng để tìm lại toàn cảnh. | Một clip nạp sẵn từ camera cố định, đã có dữ liệu bám vết. |
| P0 · Đối chiếu | Thấy điều kiện đã hiểu, kết quả và video cùng lúc trên laptop. Chọn thẻ để thấy vùng, điểm xét và bằng chứng đúng mốc. | Dùng lại trình phát, khung người, ảnh và zoom hiện có. Giữ chế độ xem chi tiết nếu thiếu thời gian ghép hai cột. |
| P1 · Chỉ mở sau khi P0 chạy xuyên suốt | Gom mốc sát nhau, mở danh sách để chọn chính xác. Tiếp đến là ghim hai mốc để so bằng chứng. | Chọn tối đa một việc trước giờ khóa tính năng. Ưu tiên mốc sát nhau. |

**Bỏ tìm tiếp bằng ảnh khỏi đợt này, kể cả thử nghiệm phụ.** Ảnh camera chỉ để chọn nguồn và vị trí. Giữ model và chỉ mục đang chạy. Fine-tune cần dữ liệu gán nhãn riêng và phép so sánh trên tập giữ lại. Không đưa thay đổi model vào đường demo hôm nay.

## 1. Thiết kế trang mở đầu

Trên [VNAI](https://c5-app-t065.nguyenvinh181.click/), khi rê chuột từ mép phải sang nút bên trái, đầu robot đổi hướng, vòng tròn và các điểm nền chuyển động trong khi chữ và nút giữ vị trí. Tái tạo cảm giác được phản hồi ngay bằng hình, chữ và mã riêng cho footage-search.

| Thành phần | Thiết kế đề xuất |
| --- | --- |
| Khung trang | Nền trắng xanh dịu, chữ đậm màu mực, xanh đậm `#07695a` và bạc hà `#91dfc4` từ ứng dụng. Logo khung ngắm phía trái, liên kết “Kho video” và “Tra cứu” phía phải. |
| Bên trái | Tiêu đề hai dòng **“Từ một mô tả / đến đúng đoạn video”**. Dòng phụ “Nhập đặc điểm, khoanh nơi bạn nhớ và mở lại khoảnh khắc cần kiểm tra.” Hai nút **Bắt đầu tra cứu** và **Thử với áo trắng**. |
| Bên phải | Linh vật là camera nhỏ, thân bo tròn, một ống kính có các lớp khẩu độ và điểm phản quang. Bên dưới là cảnh đường phố giản lược với cọc tiêu và ba dáng người. Bốn góc khung ngắm cùng hình với biểu tượng ứng dụng. Cảnh mang nhãn “Minh họa”. |
| Phản hồi | Khi trang mở, khung ngắm khép vào một lần trong khoảng 450 ms. Di chuột theo hai trục làm đầu camera quay tối đa khoảng 15°, điểm sáng dịch trong ống kính, lớp nền lệch nhẹ tối đa 8 px. Rời trang thì dừng. Rời vùng tương tác thì camera trở về giữa. |
| Khoảnh khắc chính | Khi trỏ hoặc đưa focus tới “Thử với áo trắng”, camera quay về phía cọc tiêu, khung ngắm ôm người áo trắng, từ “áo trắng” sáng lên. Bấm để điền câu và chọn clip mẫu nếu đã cấu hình đúng nguồn. Người dùng tự vẽ vùng và gửi tìm. Thiếu clip thì chỉ điền câu và mời chọn nguồn. |
| Điều hướng | Đề xuất mở trang giới thiệu ở `/` và `#gioi-thieu`. Giữ đường vào thẳng `#tra-cuu` và `#kho-video`. Nút logo quay về giới thiệu. Không bỏ câu đang nhập khi đi và quay lại. Không khởi chạy tìm, gọi model hay xin quyền camera từ phần minh họa. |

Dùng SVG tự vẽ, CSS và JavaScript sẵn có. Cập nhật chuyển động theo `requestAnimationFrame` khi có thay đổi. Dừng khi tab ẩn, không để vòng lặp chạy cạnh player. Ở 390 px, đặt tiêu đề và nút trước cảnh, tránh cuộn ngang. Chạm hoặc bàn phím dùng được cả hai nút. Với `prefers-reduced-motion`, hiện ngay cảnh tĩnh và trạng thái focus. Bản tối giản vẫn giữ ống kính theo chuột, cắt chuyển động nền trước.

## 2. Luồng tra cứu và bằng chứng

1. **Chọn nguồn.** Tái sử dụng ảnh toàn cảnh từ `/api/clips` và `/media/clip-preview/{clip_id}`. Chọn một ảnh chỉ cập nhật nguồn. Nếu chọn live, nhiều clip hoặc clip thiếu tracking, giải thích điều kiện để khoanh vùng và vẫn cho tra cứu thường. Phân biệt “Khu vực camera” với “Vùng trong hình”.
2. **Vẽ và sửa.** Kéo theo mọi chiều trên phần ảnh thực, bỏ viền đen do co giãn. Có nút “Vẽ lại”, “Bỏ vùng” và phương án chọn bằng hai góc qua bàn phím. Khi đổi nguồn, xóa vùng cũ và báo rõ. Khi chỉ sửa câu, giữ vùng. Câu ví dụ là “người mặc áo trắng”. Vị trí cọc tiêu đến từ hình chữ nhật do người dùng vẽ.
3. **Kiểm tra phạm vi.** Hiện các nhãn nguồn, thời gian, vùng và điều kiện ngoại hình do API trả. Giữ màu cùng vật, chẳng hạn “ba lô tím”. Phân biệt điều kiện đang chỉnh và điều kiện của lượt đã chạy. Tóm tắt tiến độ trên một dòng. Thu gọn số liệu thật về thời gian và phạm vi trong “Cách tìm”. Không hiện log thô.
4. **Đối chiếu.** Trên laptop, bên trái là danh sách thẻ, bên phải là video và điều kiện của thẻ đã chọn. Trên điện thoại mở chi tiết toàn chiều rộng và quay lại đúng thẻ. Tại mốc bằng chứng, vẽ vùng và chấm giữa cạnh dưới khung người trên toàn cảnh. Khi xem mốc khác của track, đánh dấu rõ đó là ngữ cảnh và giữ riêng kết luận của mốc gốc. Không kéo khung qua khoảng mất dấu.
5. **Hiểu kết quả.** Giữ thứ tự và tỷ lệ điều kiện khớp hiện có. Cho xem “Tất cả”, “Khớp đủ” hoặc “Cần kiểm tra”. Ghi bằng chữ từng trạng thái khớp, trái mô tả, chưa xác minh. Nếu rỗng, đề nghị “Tìm lại toàn cảnh” có xác nhận bằng chính cú bấm. Chỉ bỏ vùng, giữ câu, clip và giờ. Nếu thiếu dữ liệu vị trí, nêu số quan sát chưa thể xét.
6. **Nếu kịp P1.** Từ các mốc có sẵn, gộp các nút bị chồng theo độ rộng hiển thị. Bấm cụm để chọn từng thời điểm bằng chuột hoặc bàn phím. Giữ trục theo clip khi thiếu giờ ghi. Nếu làm so sánh thay thế, chỉ lưu hai lựa chọn trong phiên và đối chiếu từng điều kiện tại hai mốc độc lập.

Cách chọn điểm theo [Frigate Zones](https://docs.frigate.video/configuration/zones/). Cách nhóm để duyệt nhanh tham khảo [Frigate Review](https://docs.frigate.video/usage/review/). Điểm riêng của nhóm là người dùng vẽ vùng **sau khi đã lập chỉ mục** và có thể mở đúng mốc để kiểm tra cả vị trí lẫn ngoại hình.

## 3. Hợp đồng kỹ thuật đề xuất

- Mở rộng `POST /api/search` với trường tùy chọn `roi`. Ví dụ rút gọn dưới đây dùng tên nguồn minh họa. Giao diện lấy khóa thật từ kho. Chỉ nhận một nguồn upload xác định, một phiên bản đã công bố và tọa độ hữu hạn thỏa `0 ≤ left < right ≤ 1`, `0 ≤ top < bottom ≤ 1`.

```json
{
  "query": "người mặc áo trắng",
  "interpret": true,
  "source_types": ["upload"],
  "source_keys": ["upload:clip-demo"],
  "roi": {"run_id": "run-demo", "left": 0.65, "top": 0.51, "right": 0.93, "bottom": 0.92}
}
```

- Kiểm tra phiên bản ảnh và dữ liệu cùng `published_run`. Nếu run đổi, báo cần tải lại ảnh và vẽ lại. Sai nguồn, vùng rỗng hoặc tọa độ sai thì trả lỗi có hướng sửa. Không tự chuyển sang toàn cảnh. Đường không có `roi` giữ nguyên tìm upload, live và hỗn hợp.
- Sau khi giao các điều kiện nguồn và thời gian ở `_scope`, đọc `tracks.json` một lần cho run. Nối chính xác theo `(run_id, track_id, offset_ms)`. Xét điểm `((left + right) / 2, bottom)` của khung người, kể cả trên biên. Dữ liệu thiếu hoặc hỏng vào nhóm chưa xác minh. Tuyệt đối không lấy vị trí của mốc gần nhất bù cho mốc đang xét.
- Lọc trước khi chọn ứng viên, xác minh và gộp theo track, áp dụng cả đường exhaustive lẫn đường truy xuất. Giữ kiểm tra che khuất và đối tượng. Cùng track mặc áo trắng ngoài vùng ở giây 0, vào vùng ở giây 6 nhưng bị che thì chưa đủ bằng chứng áo trắng trong vùng.
- Trả vùng đã áp dụng ở `scope.roi`, kể cả nhánh dựng lại scope sau khi hiểu tiếng Việt. Đề xuất `coverage.roi` gồm số quan sát trước lọc, trong vùng, ngoài vùng và thiếu tọa độ. Tổng ba nhóm sau bằng số trước lọc. Đính kèm điểm đã xét của từng kết quả để giao diện vẽ lại. Tách số quan sát khỏi số thẻ sau gộp. Không coi số thẻ là số người duy nhất.
- Giới hạn phát biểu là “có quan sát trong vùng”. Khoảng cách giữa các caption có thể làm mất lượt đi qua ngắn. Chưa suy ra đi vào, ở lại bao lâu hay danh tính qua camera.

## 4. Phân công song song và mốc dừng

Ước lượng **4–6 giờ cho bản tích hợp** nếu có ba luồng làm song song và kho đã sẵn sàng. Lịch ví dụ bắt đầu 15h ngày 23/12, giờ Việt Nam. Giữ mốc 20h để dành tối cho tài liệu. Nếu bắt đầu muộn, giảm phạm vi theo các điểm dừng bên dưới.

| Phụ trách | Quyền sửa khi triển khai | Đầu ra bàn giao |
| --- | --- | --- |
| A · Backend | [app.py](../../footage_search/app.py), [search.py](../../footage_search/search.py), [visuals.py](../../footage_search/visuals.py), test vùng và nguồn | Hợp đồng trên, fixture giả, ảnh cùng run, bộ đếm và lỗi rõ ràng. A phụ trách luôn việc gắn phiên bản cho tệp tĩnh mới trong app.py. |
| B · Trang mở đầu | Các tệp mới `static/landing.js` và `static/landing.css` dưới `footage_search`, SVG riêng | Xuất thành phần nhận vùng chứa và hàm mở tra cứu. Bàn giao bản tĩnh sớm để C ghép rồi bổ sung chuyển động độc lập. |
| C · Giao diện tra cứu | [index.html](../../footage_search/static/index.html), [app.js](../../footage_search/static/app.js), [style.css](../../footage_search/static/style.css), mô-đun vẽ vùng | Sở hữu điều hướng, gọi thành phần B, gửi vùng cho A, hiển thị bằng chứng và xử lý trạng thái rỗng. |
| PM và QA tích hợp | Spec, kiến trúc, kiểm tra độc lập, dữ liệu đo, ảnh và lời dẫn | Chốt API trước khi tách việc. Dùng nhánh hoặc worktree riêng, ghép phần lõi trước. Ghi kết quả trên cùng bản tích hợp. |

| Giờ dự kiến | Đầu ra kiểm chứng được | Quyết định nếu trễ |
| --- | --- | --- |
| 15h–15h15 | Chốt hợp đồng và cách gọi trang, chọn clip, ghi kết quả gốc không vùng, kiểm tra dịch vụ đang chạy. | Dùng kho thử nếu model chưa phản hồi. Tách rõ thử giao diện và kiểm chứng thực tế. |
| 15h15–16h30 | B có camera nhìn theo chuột. A và C cho kéo vùng trên ảnh thật, gửi qua API, nhận đúng tập quan sát trên fixture. | **Sau 90 phút**, nếu chưa nối được vùng với đúng mốc, giữ trang mở đầu và tra cứu ổn định, trình bày bản thử vùng riêng. |
| 16h30–18h | Ghép luồng từ nút ví dụ đến video. Kiểm tra vùng rỗng, đổi clip, quay lại, giữ nhãn điều kiện và chọn mốc. | Ưu tiên phát đúng mốc. Dùng hộp chi tiết hiện có nếu bố cục hai cột ảnh hưởng player. |
| 18h–18h30 | Chạy một ca thật bằng tiếng Việt. Chỉ nhận P1 nếu P0 đã qua các ca bắt buộc. | Bỏ toàn bộ P1 khi chưa ổn. **18h30 dừng thêm tính năng.** |
| 18h30–20h | Chạy test đầy đủ, kiểm tra laptop và điện thoại, diễn tập hai lần, lưu ảnh và video dự phòng ngoài Git. | Chỉ đưa vào demo phần đã chạy lại thành công. 20h khóa bản trình bày. |
| 20h–22h | Cập nhật sơ đồ lọc, ảnh kết quả, giới hạn, bảng đo và lời nói. Xuất slide, báo cáo và mở lại bản PDF để soát. | Không để bản thử độc lập xuất hiện dưới tên tính năng đã tích hợp. |

## 5. Tiêu chí nghiệm thu

| Mã | Thao tác và kết quả bắt buộc |
| --- | --- |
| HOME-01 | Rê trái, phải, lên, xuống thấy hướng ống kính đổi. Nút và chữ đứng yên. Vào tra cứu bằng một lần bấm, mở thẳng hai liên kết cũ được, quay lại không mất nội dung. |
| HOME-02 | Màn hình 1440, 1366, 1024, 768 và 390 px không tràn ngang. Bàn phím và chạm dùng được. Giảm chuyển động cho cảnh tĩnh. Không còn vòng lặp khi đã chuyển trang. |
| ROI-01 | Vẽ thuận, ngược, đổi kích thước, có viền đen. Cùng vị trí ảnh cho cùng tọa độ. Điểm trên biên được giữ. Khung cắt vùng nhưng điểm ở ngoài bị loại. |
| ROI-02 | Vị trí và áo ở hai mốc, áo và túi ở hai người, quai đen trên ba lô tím đều không được gộp thành khớp đủ. Thiếu vị trí được đếm riêng. |
| ROI-03 | Đổi clip trùng track ID, đổi run, dùng nguồn hỗn hợp, ảnh lỗi hoặc thiếu tracking đều không dùng nhầm vùng. Bỏ vùng khôi phục luồng cũ. |
| ROI-04 | Dùng fixture có nhiều ứng viên mạnh ngoài vùng và một mốc đúng trong vùng. Mốc trong vùng vẫn vào danh sách khi giới hạn số ứng viên thấp. Kiểm tra cả nhánh hiểu tiếng Việt. |
| UX-01 | Tìm rỗng vẫn giữ phạm vi. Chỉ bấm “Tìm lại toàn cảnh” mới bỏ vùng. Phân biệt rỗng, thiếu dữ liệu và lỗi dịch vụ. Tỷ lệ khớp ghi kèm số điều kiện. |
| UX-02 | Chọn lần lượt hai thẻ rồi quay lại. Video, giờ, điểm xét và lý do thuộc đúng mốc, kể cả khi phản hồi thẻ trước về chậm. Zoom và ảnh cùng track vẫn hoạt động. |
| TIME-01 · P1 | Hai mốc sát nhau đều mở đúng khi chọn từ cụm. Không mất mốc khi đổi độ rộng. |

Khi bắt đầu sửa hành vi, cập nhật [MVP](../../docs/specs/002-local-multi-camera-mvp.md) và [UX](../../docs/specs/002-local-multi-camera-ux.md), ghi hợp đồng ở [kiến trúc](../../docs/architecture.md). Đối chiếu MVP-02/04/05/06/08/09, [RET-03/04](../../docs/specs/003-caption-and-hybrid-search.md) và [nguồn live](../../docs/specs/004-live-camera-demo.md). Dùng [kho thử](../../docs/workflow.md#kiểm-tra-giao-diện-với-kho-thử) trước, chạy `.venv/bin/python -m pytest -q` trên bản ghép và thử trình duyệt với kho thật. Ghi ca chưa chạy và lý do.

## 6. Số đo và kịch bản bảo vệ

Khảo sát ban đầu trên 10 clip có 475/475 quan sát nối được với khung người đúng mốc. Điều này cho thấy có thể tận dụng dữ liệu đã lưu. Trong bản HTML độc lập trên M004, **20 → 3** là số mốc nhắc tới áo trắng theo từ khóa tiếng Anh trước và sau lọc vùng cọc tiêu. Chỉ dùng số này khi giới thiệu bản thử, tách khỏi benchmark tìm tiếng Việt.

**Phép đo cho bản ghép.** Cố định clip, run, câu, cấu hình và ngân sách xác minh. Trước khi chạy, đánh dấu thủ công vài mốc đúng trong vùng, mốc ngoài vùng và mốc bị che. So sánh toàn cảnh, vùng gần cọc và một vùng trống. Đếm riêng mốc đúng bị loại do vị trí, do truy xuất và do xác minh. Xem lại từng ca bị mất trước khi tuyên bố lợi ích.

| Cấu hình | Quan sát xét / thiếu vị trí | Thẻ trả về | Mốc đúng trong vùng còn giữ / đã đánh dấu | Thời gian từ gửi đến mở đúng video |
| --- | --- | --- | --- | --- |
| Toàn cảnh | 152 / 0 | 25 | Chưa có nhãn | Chưa đo |
| Gần cọc tiêu | 13 / 0 | 2 | Chưa có nhãn | Chưa đo |
| Vùng trống | 0 / 0 | 0 | Không áp dụng | Không áp dụng |

- **0–10 giây** · Rê chuột, đưa camera về người áo trắng và bấm thử mẫu.
- **10–35 giây** · Cho xem kết quả toàn cảnh rồi khoanh quanh cọc tiêu. Dùng số đo thật và nói rõ đơn vị.
- **35–65 giây** · Chọn một thẻ, chỉ vào điểm xét, xem video và từng điều kiện. Đối chiếu một ca chưa xác minh nếu có.
- **65–90 giây** · Bỏ vùng để phục hồi tìm kiếm. Giải thích liên hệ với chú ý chọn lọc theo không gian và liên kết đặc điểm cùng đối tượng. Đây là động cơ thiết kế, chưa có thí nghiệm đo hoạt động thần kinh.

Nếu dịch vụ chậm, chiếu đoạn ghi hình từ lượt chạy đã kiểm chứng và nói rõ đó là bản ghi. Nếu cần ví dụ màu quai và màu ba lô, dùng ca riêng ở bên trái M004 sau khi xác nhận toàn luồng. Không ghép với vùng cọc tiêu.

**Sau bảo vệ** có thể xem xét hỏi lại câu mơ hồ, tái dùng điều kiện khi chỉ đổi bộ lọc, ghim và xuất danh sách mốc, nhập giọng nói, làm mờ phía máy chủ và phê duyệt có thời hạn. Mỗi hạng mục cần kiểm tra riêng về độ đúng, quyền xem và chi phí vận hành.
