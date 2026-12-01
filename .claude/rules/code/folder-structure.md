---
description: Áp dụng khi tạo module, runner hoặc test cho ingest, index, search và evidence.
paths:
  - "src/**"
  - "tests/**"
  - "scripts/**"
---

# Bố cục code

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Bố cục code
    A["Thêm mã hoặc test"] --> B{"Thành phần sở hữu hành vi?"}
    B -->|Ứng dụng| C["Đặt cạnh module hoặc adapter đang dùng"]
    B -->|Test| D["Đặt cùng lớp kiểm tra và fixture"]
    B -->|Công cụ repo| E["Dùng vị trí script theo kiến trúc"]
    C --> F["Đối chiếu entry point và hợp đồng"]
    D --> F
    E --> F
```

## Chọn chỗ đặt file

Đặt code theo module sở hữu hành vi trong [kiến trúc](../../../docs/architecture.md). Tạo thư mục khi có module đầu tiên sử dụng nó. Đặt schema fixture giả lập dưới `tests/fixtures/` khi lần đầu có test dùng đến.

Giữ đầu vào VLM/model tại đường phân tích và đầu vào tra cứu tại đường chỉ mục. Nếu phải đổi hợp đồng hai đường, mô tả thay đổi và kiểm tra ở cả producer lẫn consumer.

Đặt entry point gần module hoặc adapter thực sự phục vụ nó. Khi thêm integration test, dùng fixture cùng ngữ nghĩa với unit test và chạy qua adapter cần kiểm tra.

## Trước khi tạo file

Xác định entry point, người gọi và quyền sở hữu dữ liệu. Khi stack chưa chốt, để cấu trúc thật đi cùng module đầu tiên và giữ quy ước hiện có.
