# Triển khai và chẩn đoán qua ranh giới module

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Triển khai và chẩn đoán qua ranh giới module
    A["Revision, fixture và entry point"] --> B["Quan sát hành vi trước sửa"]
    B --> C["Truy dấu qua ranh giới module"]
    C --> D{"Hợp đồng có đổi?"}
    D -->|Có| E["Kiểm tra producer, consumer và dữ liệu cũ"]
    D -->|Không| F["Sửa tại module sở hữu hành vi"]
    E --> F
    F --> G["Chạy lại ca đối chứng"]
```

Dùng khi sửa lỗi qua nhiều module, thay đổi hợp đồng, hoặc thêm entry point đầu tiên.

## Xác định nơi sai

1. Cố định revision, dữ liệu, cấu hình và lệnh. Chọn fixture tối thiểu vẫn gặp vấn đề. Nếu lỗi không tái hiện, ghi điều kiện đã thử và tín hiệu cần thu tiếp.
2. Lần từ entry point qua các ranh giới có thể làm mất ý nghĩa dữ liệu. Với evidence sai mốc, so offset từ observation, kết quả query, payload API và lệnh seek, theo cùng source/run/evidence. Thay một biến mỗi lần để loại giả thuyết. Dùng fixture giả lập và log tối thiểu.
3. Giữ ca đối chứng gần nơi lỗi xảy ra. Sau khi sửa, chạy cùng điều kiện và kiểm tra đường gọi có thể bị ảnh hưởng. Ghi nguyên nhân theo bằng chứng thu được.

## Kiểm tra hợp đồng đã đổi

| Thay đổi | Điều cần xác nhận |
| --- | --- |
| Thiếu trường hoặc thêm trạng thái | Producer và consumer cũ hiểu giá trị thiếu như thế nào, và UI còn phân biệt `unknown` với `false` ra sao |
| Đơn vị hoặc biên thời gian | Nơi chuyển đổi, đơn vị trên hợp đồng, quy ước biên interval và offset tại đầu video |
| Nhóm hoặc truy xuất evidence | Phạm vi khóa, thứ tự lọc và nhóm, đối chiếu lại nguồn và run khi trả kết quả |
| Retry hoặc ghi nhiều bước | Đơn vị ghi, dữ liệu tồn tại sau lỗi, cách chọn run phục vụ và trạng thái sau lượt chạy lại |
| Entry point đầu tiên | Một lệnh chạy được từ checkout, fixture có kỳ vọng, README và phạm vi nghiệm thu |

[Systematic Debugging](https://github.com/obra/superpowers/blob/main/skills/systematic-debugging/SKILL.md), [Kiến trúc footage-search](../../docs/architecture.md).
