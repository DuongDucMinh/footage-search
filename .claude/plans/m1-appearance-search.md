# Kế hoạch M1 · Tra soát từ quan sát có sẵn

  ## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Kế hoạch M1 · Tra soát từ quan sát có sẵn
    A["Fixture quan sát giả lập"] --> B["Chọn entry point nhỏ nhất"]
    B --> C["Lọc source và đánh giá tại từng mốc"]
    C --> D["Nhóm track và trả evidence đúng scope"]
    D --> E["Phản hồi theo unknown và coverage"]
    E --> F["Chạy nghiệm thu AC-01 đến AC-06"]
```

## Phạm vi và trạng thái

Trạng thái **chờ triển khai**. Đây là các ca đối chứng cho khớp đầy đủ trong M1. [Kế hoạch MVP local](local-multi-camera-mvp.md) giữ thứ tự triển khai hiện hành và phần bổ sung về kết quả khớp một phần. Fixture ví dụ ở [spec 001](../../docs/specs/001-search-by-appearance.md).

## Các bước và tiêu chí nghiệm thu

| Bước | Kết quả cần có | Nghiệm thu |
| --- | --- | --- |
| 1 | Chọn điểm vào nhỏ nhất cho phép chạy fixture giả lập và ghi lệnh vào README | Có cách tái lập các ca AC-01 đến AC-06 |
| 2 | Lọc theo source, đánh giá điều kiện trên quan sát và nhóm theo khóa track có scope | AC-01, AC-02, AC-06 |
| 3 | Trả evidence hợp lệ và diễn đạt tình trạng chưa có kết quả theo lý do | AC-03, AC-04, AC-05 |
| 4 | Kiểm tra lại cả luồng tích hợp qua điểm vào, đính kèm bằng chứng | Lệnh, fixture, kết quả và revision hoặc phạm vi diff |

M1 kết thúc ở kết quả tra cứu có đủ scope và offset để đưa cho player khi có. Giữ ca fixture ở mức kiểm tra hợp đồng khi thêm UI hoặc index. Các câu hỏi về ingestion, model và latency nằm ở [phạm vi dự án](../../docs/project.md). Dùng [mẫu task](../../docs/templates/task.md) khi giao một bước qua phiên khác.

## Kiểm tra khi hoàn thành từng bước

Cố định fixture, revision và entry point. Với AC-01, kiểm tra evidence thuộc mốc được phép. Với AC-02 và AC-03, kiểm tra riêng quan sát rời mốc và thiếu bằng chứng. Với AC-04/05, giữ nguyên quan sát, chỉ đổi coverage. Với AC-06, dùng evidence ở hai nguồn phân biệt được.

Ghi lệnh thật sau khi chạy. Khi chưa có runner, ghi ca đã thiết kế cùng điều kiện còn thiếu. Khi thay đổi phụ thuộc hoặc hợp đồng đầu vào, cập nhật thứ tự bước và acceptance ID bị tác động trước khi dùng kết quả cũ.
