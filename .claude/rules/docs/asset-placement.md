---
description: Áp dụng khi chọn fixture hoặc ghi kết quả thử nghiệm vào tài liệu.
paths:
  - "docs/specs/**"
  - "docs/benchmarks/**"
  - "tests/fixtures/**"
---

# Fixture, nguồn và kết quả thử nghiệm

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Fixture, nguồn và kết quả thử nghiệm
    A["Fixture hoặc kết quả thử nghiệm"] --> B{"Có thể chia sẻ và đủ nhỏ?"}
    B -->|Có| C["Đặt theo fixture hoặc tài liệu sở hữu"]
    B -->|Chưa| D["Giữ file gốc ngoài Git"]
    C --> E["Ghi nguồn hoặc cách tái tạo"]
    D --> F["Ghi tóm tắt phép đo có thể chia sẻ"]
```

## Quyết định nơi lưu

Commit fixture nhỏ, tái lập được và có quyền sử dụng rõ ràng. File mô tả fixture cần nêu cách tạo hoặc nguồn và những ca mà fixture đại diện.

Giữ footage, ảnh cắt từ nguồn thật, model weights và kết quả benchmark đầy đủ trong các vùng cục bộ đã ignore. Khi dẫn benchmark trong tài liệu, ghi commit, cấu hình, dữ liệu và phương pháp đo.

Ghi fixture nào là giả lập và benchmark nào dùng dữ liệu thực. Với file sinh từ script, ghi đầu vào và đường tái tạo ở tài liệu sở hữu phép kiểm tra.

## Ngoại lệ và tự kiểm

Giữ file ở đường dẫn chuẩn mà công cụ hoặc fixture manifest yêu cầu. Kiểm tra giấy phép, dữ liệu nhận dạng, kích thước và cách tái tạo trước khi thêm asset.
