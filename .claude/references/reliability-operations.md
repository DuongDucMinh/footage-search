# Quan sát và khôi phục luồng tra soát

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Quan sát và khôi phục luồng tra soát
    A["Tác vụ người dùng hoặc sự cố"] --> B["Chọn điểm đo và phạm vi"]
    B --> C{"Thiết kế hay phục hồi?"}
    C -->|Thiết kế| D["Định nghĩa SLI, ngưỡng và hành động"]
    C -->|Phục hồi| E["Khoanh source hoặc run và chọn bước an toàn"]
    E --> F["Xác minh truy vấn, coverage và evidence"]
    D --> G["Runbook và bằng chứng"]
    F --> G
```

Bắt đầu bằng tác vụ của người dùng và hợp đồng đang có. Các tình huống dưới đây là gợi ý thiết kế, cần xác nhận với triển khai và môi trường thực tế.

| Triệu chứng | Tín hiệu phân biệt | Dấu hiệu đã phục hồi |
| --- | --- | --- |
| Ingest dừng hoặc kẹt | Trạng thái job, tuổi job hoặc khoảng thời gian từ lần cập nhật cuối, số lần retry | Job hoàn thành hoặc hiển thị đúng giới hạn coverage. Chạy lại cùng đầu vào giữ trạng thái theo hợp đồng |
| Index chưa cập nhật hoặc lỗi | Khoảng cách giữa quan sát đã ghi và dữ liệu phục vụ query theo source/run | Query thấy bản dữ liệu hợp lệ, trả đúng evidence và coverage |
| Query chậm hoặc lỗi | Latency và tỷ lệ lỗi theo cửa sổ đo, backlog hoặc độ bão hòa liên quan | Query qua điểm vào thực tế trở lại mức mong đợi và chạy đúng trên fixture |
| Evidence khó mở hoặc sai mốc | Kết quả mở clip, nguồn và offset gắn với evidence, lỗi seek hoặc media | Mở đúng nguồn và mốc bằng chứng từ kết quả tra soát |

- Với SLI, ghi sự kiện tốt, mẫu số, phạm vi, cửa sổ và điểm đo. Ghi ngưỡng SLO đang đề xuất và số đo thực tế nếu có. Đo query, độ mới của index và mở evidence theo điểm thất bại riêng nếu người dùng chịu các tác động khác nhau.
- Runbook tối thiểu gồm triệu chứng, bước xác định nguồn/lần xử lý, kiểm tra an toàn, điều kiện chạy lại, điều kiện dừng và xác nhận sau phục hồi. Nếu chạy lại có thể tạo run mới, kiểm tra cách chọn run phục vụ và cách giữ bằng chứng cũ nhất quán.
- Với incident thực tế, ghi thời điểm, phạm vi, điều đã quan sát và người phụ trách thao tác. Dùng correlation ID trong log hoặc trace hiện có để nối các bước. Tránh đưa ID có độ phân biệt cao như `track_id` vào nhãn metric tổng hợp.
- Sau khi xác nhận phục hồi, đưa lỗi lặp lại hoặc khoảng trống quan sát vào backlog. Bàn giao tác động, bằng chứng, owner và cách kiểm tra cải tiến cho Project Manager hoặc chủ task.

[Google SRE Monitoring Distributed Systems](https://sre.google/sre-book/monitoring-distributed-systems/).

## Thiết kế phép đo hoặc runbook

1. Chọn một hành vi ưu tiên và nguồn đo. Ví dụ với mở evidence, mẫu số là lần mở hợp lệ, sự kiện tốt là mở đúng nguồn và offset trong điều kiện mục tiêu. Ghi cách đo offset và cách xử lý yêu cầu bị hủy. Với truy vấn và độ mới của index, dùng mẫu số và cửa sổ tương ứng.
2. Khi có baseline và đối tượng nhận cảnh báo, xác định ngưỡng, cửa sổ, hành động và cách thử cảnh báo. Gắn ID nguồn/run vào log hoặc trace đã lọc theo quyền truy cập. Giữ nhãn metric ở tập hữu hạn như loại job, trạng thái hoặc loại lỗi.
3. Với phục hồi, ghi revision hoặc run trước lỗi, thao tác đã thực hiện và bằng chứng theo thứ tự thời gian. Khi dùng lại fixture, kiểm tra cả coverage lẫn đường truy xuất evidence. Theo dõi cửa sổ đủ để phát hiện lỗi quay lại nếu runbook có yêu cầu.
