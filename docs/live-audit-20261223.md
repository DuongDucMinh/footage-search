# Kiểm tra tìm người trên video thu trực tiếp và video đã nạp

Ngày 23/12/2026. Đã dùng ứng dụng tại cổng 8765 và Qwen3-VL 2B qua tunnel có sẵn. Các phép thử chỉ đọc phiên đã lưu, phát lại đoạn ngắn hoặc chạy trên bản sao tạm. Không thu mới từ webcam, sửa chú thích hay ghi đè quỹ đạo cũ.

## Vì sao tìm trên camera khác tìm trong video đã nạp?

| Bước | Video đã nạp | Camera |
|---|---|---|
| Lấy ảnh | Worker đọc video tuần tự, mặc định xét mỗi 4 frame, tương đương 6 ảnh/giây nếu nguồn 24 fps | Trình duyệt gửi ảnh mẫu khoảng 200 ms/lần. Khi detector bận, giữ ảnh mới nhất. Video do MediaRecorder lưu theo luồng riêng |
| Chọn người | YOLO11n và ByteTrack. Xét mô tả lúc bắt đầu track và sau mỗi khoảng tối thiểu 6 giây | Cùng detector và tracker. Còn có giới hạn kích thước, hàng đợi, ngân sách mặc định 2 ảnh/giây cho cả phiên, ưu tiên người chưa được xét và thời gian chờ |
| Công bố | Chỉ tìm trên lần xử lý đã công bố | Máy chủ đóng dần các cửa sổ 5 giây. Mẫu bị bỏ vẫn có thể nằm trong đoạn đã lưu. Mốc có thể tra cứu không đảm bảo mọi người đều có mô tả |
| Tìm và xác minh | Tìm trên mô tả đã lập chỉ mục, BM25 và các quy tắc, có thể gọi model đọc văn bản | Cố định phiên bản từng phiên, truy xuất và có thể gọi Qwen để kiểm tra trang phục trên ảnh toàn cảnh đánh dấu người cùng ảnh cắt, tối đa 12 lượt mỗi nhánh. Gọi qua mạng và dùng chung GPU với mô tả ảnh |

## Kiểm tra kho và trình phát

Đã đối chiếu **112 quan sát** qua API bằng chứng với phiên bản quỹ đạo. Cột cuối đếm mốc có liên kết với một track và có mẫu cách mốc tối đa 180 ms. Một mẫu chỉ xác nhận vị trí tại mốc đó.

| Phiên | Độ dài video / mốc tra cứu (giây) | Khung gốc hợp lệ | Có mẫu quỹ đạo gần mốc |
|---|---:|---:|---:|
| CF1 | 108,800 / 108,800 | 57/57 | 57/57 |
| TRO-2 | 105,933 / 105,868 | 19/19 | 19/19 |
| TRO-1 | 72,000 / 70,000 | 36/36 | 2/36 |

CF1 báo 92 tác vụ mô tả được nhận, 57 hoàn tất và 35 lượt bỏ qua. Phiên đã dừng một phần và có thông báo kết quả mô tả đến muộn. Sổ xử lý từng cửa sổ trên VPS ghi nhận 23 ảnh được thay bằng ảnh mới hơn của cùng track, 10 ảnh hết hạn khi dừng và 2 ảnh quá thời gian chờ. TRO-2 hoàn tất 19/19. Với TRO-1, [lần khôi phục trước](live-garment-ownership-tracking-audit-20261211.md) ghi nhận 31 trường hợp khung chồng nhau và 3 trường hợp thiếu liên kết duy nhất. Bản sửa hiển thị khung gốc khi quỹ đạo thiếu. Không tự đoán quỹ đạo cho 34 mốc này.

Trình duyệt đã hiển thị ảnh đại diện rộng 480 px cho cả ba phiên. Câu “Người đeo kính” trả về bốn thẻ CF1, hai thẻ TRO-1 và một thẻ TRO-2. Đã mở cả bảy thẻ, kiểm tra vị trí video và khung tại mốc đầu của từng thẻ. TRO-2 có khoảng theo dõi 0–105,8 giây. CF1 có cả mốc đơn và khoảng ngắt. TRO-1 chỉ hiện khung gốc tại 0,259 và 58,665 giây trong hai thẻ đã thử. Không kết luận đúng danh tính hoặc độ chính xác từ số lượng thẻ.

## Tốc độ và chất lượng

Trên ứng dụng đang chạy, “Người mặc áo trắng” trả 25 thẻ M004 sau 440 ms và 3 thẻ M002 sau 652 ms. M004 đi từ 152 quan sát qua 50 ứng viên đến 25 thẻ. Cùng câu ở CF1 mất 43,244 giây trong lần có tải đồng thời. Lúc 35,689 giây, mô tả lặp nhiều lần áo trắng trong khi người ở giữa ảnh mặc áo sẫm và có người áo trắng phía sau. Với TRO-1, phép đo trực tiếp nhánh cloud dùng điều kiện cố định “white shirt” mất 167,149 và 166,887 giây trong hai lượt, mỗi lượt 12 lần gọi xác minh ảnh. Các phép đo khác đường gọi, tải và điều kiện tiếng Anh nên không dùng để tính hệ số tăng tốc.

### Phát lại tách biệt trước khi triển khai

Dùng bản sao SQLite và tracks của video đã nạp. Với camera, lấy các mốc đã công bố, mô tả, facts, ảnh ứng viên và khung gốc qua API, chạy hai nhánh máy chủ trên Mac bằng FastAPI TestClient. Qwen vẫn chạy trên VPS. Câu “Người mặc áo trắng” được gửi theo thứ tự trong bảng. Từ lượt thứ hai của M004, ứng dụng đã lưu kết quả tách câu. Thời gian dưới đây không tính bước chuẩn bị bản sao, truyền ảnh ban đầu hay phát video. Môi trường thử không tái tạo đầy đủ các bản review đã lưu trên cloud. Đây là số đo của lần phát lại, chưa phải cam kết thời gian trên VPS.

| Nguồn | Lượt đầu | Lặp lại | Số thẻ mỗi lần | Lượt xác minh ảnh mới |
|---|---:|---:|---:|---:|
| M004 | 637 ms | 30 ms | 25 | Không áp dụng |
| M002 | 9 ms | 9 ms | 3 | Không áp dụng |
| CF1 | 428 ms | 455 ms | 0 | 0 / 0 |
| TRO-2 | 391 ms | 378 ms | 0 | 0 / 0 |
| TRO-1 | 12,532 giây | 3,868 giây | 4 | 9 / 2 |

CF1 không còn trả về mốc sai 35,689 giây. Không có thẻ xác minh được không đồng nghĩa với việc không có người áo trắng. Cơ chế kiểm tra độ sáng chỉ áp dụng khi mô tả áo trắng hoặc đen bị lặp từ ba lần. Với vùng trung tâm 14 × 12 trên ảnh xám 32 × 32, tạm bỏ khẳng định áo trắng nếu trung vị dưới 65 và mọi điểm dưới 175. Với áo đen, hai ngưỡng tương ứng là trên 190 và mọi điểm trên 80. Đây là quy tắc thử nghiệm, có thể bỏ sót khi ánh sáng lệch mạnh hoặc người bị che. Không dùng độ sáng để tự xác nhận màu.

### Phát lại detector

Mỗi nguồn lấy 10 ảnh cách nhau 200 ms, dùng cùng YOLO11n và ByteTrack sau khi làm nóng. Chạy qua FramePipeline với bộ nhận giả lập, không đo thời gian mô tả của Qwen ở bước này. Dùng đoạn đầu M004, TRO-1, TRO-2 và đoạn thứ tự 18 của CF1.

| Nguồn | Khung người phát hiện ở cả hai lần | Ảnh chọn trước → sau | Ảnh chọn có chồng người trước → sau |
|---|---:|---:|---:|
| M004 | 133 | 1 → 4 | 0 → 0 |
| CF1 | 34 | 4 → 3 | 1 → 0 |
| TRO-2 | 10 | 1 → 1 | 0 → 0 |
| TRO-1 | 31 | 3 → 4 | 3 → 3 |

Bản mới nhận thêm ảnh người đứng hẹp và ưu tiên vùng không chồng người khi các yếu tố khác bằng nhau. Chưa đo chất lượng trên bộ nhãn độc lập, độ trễ p95 hoặc độ ổn định khi thu dài. Những thay đổi lúc thu chỉ tác động đến các phiên mới.

## Kiểm thử hồi quy

- Chạy `.venv/bin/python -m pytest -q` để kiểm tra toàn bộ Python, gồm các ca vùng, giữ phiên bản, giới hạn xác minh, khung hẹp, hàng đợi và nhận nhầm màu.
- Chạy `node --test tests/*.mjs` để kiểm tra ảnh đại diện, khung gốc, ghim quỹ đạo, khoảng mất dấu và mốc của đoạn ngắn.
- Xem [spec live](specs/004-live-camera-demo.md) và [hướng dẫn vận hành](live-startup.md).

Trước lần kiểm tra chồng người bổ sung, 396 kiểm thử Python và 5 kiểm thử JavaScript đã đạt. API tìm trực tiếp từng phiên đã trả HTTP 503 sau khoảng 40 giây ở TRO-1. Kiểm thử hồi quy tái hiện việc proxy dùng sai thời hạn chờ. Proxy cũ dùng thời hạn của một lượt gọi model cộng 10 giây. Nay cả API trực tiếp và API hợp nhất đọc `LIVE_SEARCH_TIMEOUT_SECONDS` cho cả truy vấn, mặc định 180 giây. Thời hạn này là giới hạn chờ và không phản ánh tốc độ thực tế.

## Đo lại sau khi cập nhật hai tiến trình trên hệ thống thật

Ngày 23/12/2026, đã sao lưu SQLite, kiểm tra không có phiên đang thu, tác vụ đang chạy, đoạn chờ gửi hay hàng đợi mô tả trước khi khởi động lại ứng dụng Mac và backend camera. Giữ nguyên máy ảo, Ollama và SSH tunnel. Đã đối chiếu 37 tệp triển khai, các bảng dữ liệu và mã băm 1.016 tệp cục bộ cùng 374 tệp trên VPS. Không phát hiện thay đổi ở dữ liệu đã kiểm tra.

Đo thời gian từ khi gửi HTTP POST đến khi nhận JSON qua `/api/search` ở cổng 8765, bật phân tích câu tiếng Việt. Mỗi dòng có một lần đo trước và hai lần đo sau. Lần đầu theo từng nguồn có thể dùng lại điều kiện đã tách ở nguồn trước. Cùng câu lặp lại cũng có thể dùng lại kết luận ảnh hợp lệ. Số đo chưa tính tải ảnh và phát video.

| Câu tìm | Nguồn | Trước (ms) | Sau (ms) | Lặp lại (ms) | Số thẻ trước → sau |
|---|---|---:|---:|---:|---:|
| Người mặc áo trắng | M004 | 9.126 | 541 | 33 | 25 → 25 |
| Người mặc áo trắng | M002 | 14.322 | 10 | 10 | 3 → 3 |
| Người mặc áo trắng | CF1 | 84.898 | 727 | 717 | 1 → 0 |
| Người mặc áo trắng | TRO-2 | 1.247 | 641 | 669 | 0 → 0 |
| Người đeo kính | CF1 | 1.026 | 971 | 612 | 4 → 4 |
| Người đeo kính | TRO-1 | 1.106 | 618 | 609 | 2 → 2 |
| Người đeo kính | TRO-2 | 1.017 | 665 | 640 | 1 → 1 |
| Người mặc áo trắng | TRO-1 | 168.553 | 4.271 | 2.556 | 4 → 2 |

Ba dòng đầu ở lần đo trước có truy vấn khác dùng chung GPU. Chỉ riêng M004 từng mất 440 ms khi ít tải. Không thể quy toàn bộ chênh lệch cho thay đổi mã. Trên TRO-1, lượt áo trắng cũ gọi 12 lần xác minh ảnh, ghi nhận 12 lỗi và 21.456 token đầu ra. Sau lần cập nhật đầu tiên còn 9 lượt, 16,478 giây và 4 thẻ. Sau khi bổ sung kiểm tra chồng người còn 3 lượt, 257 token đầu ra, 4,271 giây và 2 thẻ. Vẫn có một phản hồi model không hợp lệ chạm giới hạn 128 token khi lặp lại. Ứng viên đó vẫn chưa xác minh và phải thử lại ở truy vấn sau.

### Kiểm tra chất lượng tại từng mốc

- Trong 5 thẻ áo trắng ban đầu trên ba camera, kiểm tra ảnh cắt và toàn cảnh cho thấy 3 thẻ gán áo người khác cho mục tiêu. CF1 ở 00:35.689 có người áo trắng phía sau. TRO-1 ở 00:29.262 và 00:43.063 có vai áo trắng phía trước. Bản cuối loại ba mốc này và giữ hai mốc TRO-1 ở 00:00.259 và 00:28.062. Mốc đầu chỉ thấy một phần áo do cận cảnh.
- Với câu chỉ tìm áo trắng và khung người nhỏ hơn 10% diện tích ảnh có nguy cơ chồng lấn, kiểm tra ảnh cắt 32 × 32. Điểm trắng có cả ba kênh RGB từ 140 và chênh lệch tối đa 30. Nếu toàn ảnh có ít nhất 5% điểm trắng nhưng vùng giữa phía trên (12 × 8) có dưới 10%, chuyển sang chưa đủ bằng chứng. Không dùng phép thử này để xác nhận màu. Đây là ngưỡng thử nghiệm trên chính các ca đã kiểm tra, có thể bỏ sót khi bị che hoặc thiếu sáng. Chưa có nhãn độc lập để đo precision hay recall tổng thể.
- Bảy thẻ đeo kính giữ nguyên camera và mốc, ảnh tại CF1 ở 00:23.288 khá mờ. Cả 9 thẻ của hai câu có bbox gốc đúng ID và thời gian, máy chủ trả HTTP 206 khi đọc 1 KiB đầu video. Bốn thẻ TRO-1 chỉ có khung gốc, một thẻ CF1 có một điểm. Bốn thẻ còn lại có lần lượt 24, 17, 345 và 530 mẫu. Một quan sát TRO-1 được trả về ở cả hai câu.
- Sau khi đã tìm theo từng nguồn, tìm gộp ba phiên ba lần cho mỗi câu. Áo trắng mất 2.770, 2.787 và 2.822 ms. Đeo kính mất 1.051, 1.093 và 1.071 ms. Các lần lặp giữ nguyên mốc. Trên trình duyệt, phần “Điều kiện AI đã hiểu” hiển thị “áo trắng”. Phần “Quá trình tìm kiếm” ghi 3/3 phiên, 112 quan sát, 80 mốc ứng viên, 2 kết quả và 2,82 giây xử lý phía máy chủ.
- Kiểm thử cuối đạt 400 ca Python và 5 ca JavaScript. Chưa đo độ trễ từ lúc thu một phiên mới đến lúc tra cứu được, hoặc độ ổn định khi thu dài.
