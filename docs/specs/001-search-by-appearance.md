# Spec 001 · Tra soát theo ngoại hình

Trạng thái **ca kiểm thử cho kết quả khớp đầy đủ**. Input là tập quan sát có sẵn. Các ca bên dưới kiểm tra điều kiện đạt khớp đầy đủ, trạng thái thiếu bằng chứng và giới hạn nguồn. Xem [spec 002](002-local-multi-camera-mvp.md) cho hành vi MVP, gồm cách hiển thị và xếp hạng kết quả khớp một phần.

## Hành vi

Người dùng chọn một nguồn video và tìm “mặc áo đỏ và đeo ba lô đen”. Với mỗi track khớp, trả một kết quả có ID trong phạm vi nguồn/lần xử lý và mốc bằng chứng đã xác nhận đủ hai điều kiện. Nếu có nhiều mốc khớp trong cùng track, kết quả có thể giữ nhiều mốc. Cho phép tầng trình bày mở video tại các mốc đó sau khi có player.

Điều kiện được đánh giá với ba giá trị `true`, `false` và `unknown`. Điều kiện `AND` khớp khi cả hai vế là `true` trong cùng quan sát hoặc khoảng chồng lấp có bằng chứng. Một vế `false` đủ xác định `AND` là `false` tại mốc đó. Khi thiếu thông tin để xác định kết quả, giá trị là `unknown`; nếu coverage chưa đủ và chưa tìm thấy match, báo giới hạn quan sát.

## Fixture minh họa

Các dòng dưới đây mô tả dữ liệu giả lập của nguồn `clip-a`, lần xử lý `run-1`. Các mốc tính từ đầu video.

| Track | Mốc | Mặc áo đỏ | Đeo ba lô đen | Evidence ID |
| --- | --- | --- | --- | --- |
| A | 6 s | true | true | e1 |
| A | 8 s | true | true | e2 |
| B | 4 s | true | false | e3 |
| B | 12 s | false | true | e4 |
| C | 7 s | true | unknown | e5 |
| D | 9 s | false | false | e6 |

## Nghiệm thu

| ID | Thiết lập | Kỳ vọng |
| --- | --- | --- |
| AC-01 | Tìm trên dữ liệu có A tại 6 s và 8 s | Một kết quả A với tham chiếu bằng chứng hợp lệ trong `clip-a` tại một hoặc cả hai mốc khớp |
| AC-02 | Tìm trên dữ liệu chỉ có B | Không có match xác nhận. Hai quan sát ở 4 s và 12 s không tạo thành một match |
| AC-03 | Tìm trên dữ liệu chỉ có C, vùng vai bị che | Không khẳng định C khớp hay không đeo ba lô. Trả trạng thái thiếu bằng chứng |
| AC-04 | Chỉ có D và nguồn được đánh dấu phân tích đầy đủ theo cấu hình | Trả không tìm thấy match trong phạm vi đã phân tích, kèm phạm vi tìm |
| AC-05 | Chỉ có D nhưng nguồn được đánh dấu phân tích một phần | Trả chưa tìm thấy match trong dữ liệu có sẵn, kèm trạng thái coverage chưa đủ |
| AC-06 | Nguồn khác cũng có track A với cùng ID tracker và cùng điều kiện khớp | Khi lọc `clip-a`, chỉ trả bằng chứng từ `clip-a` |

Kiểm thử M1 có thể gọi hàm hoặc API tra soát với các bản ghi fixture và kiểm tra cấu trúc kết quả. Chạy player, độ chính xác model, latency và recall trên video thật thuộc các thử nghiệm tiếp theo. Xem [phạm vi](../project.md) và [luồng dữ liệu](../architecture.md).
