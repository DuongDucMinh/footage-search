---
description: Áp dụng khi cập nhật spec, kiến trúc, ADR hoặc hướng dẫn chạy.
paths:
  - "docs/**"
  - "README.md"
---

# Nơi lưu tài liệu

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Nơi lưu tài liệu
    A["Cần tạo hoặc sửa tài liệu"] --> B{"Nội dung thuộc về đâu?"}
    B -->|Hành vi| C["Spec và acceptance ID"]
    B -->|Hợp đồng| D["Kiến trúc hoặc ADR"]
    B -->|Cách chạy| E["README"]
    B -->|Cấu hình agent| F["Nguồn trong .claude"]
    C --> G["Kiểm tra link và tài liệu gọi tới"]
    D --> G
    E --> G
    F --> H["Đồng bộ bản sinh"]
```

## Cấu trúc đích

Đặt hành vi và acceptance ID trong `docs/specs/`. Đặt hợp đồng module trong [architecture](../../../docs/architecture.md), quyết định dài hạn trong `docs/decisions/` và lệnh đã chạy được ở [README](../../../README.md).

Mô tả mỗi thông tin tại nơi sở hữu nó. Khi cần dùng lại, liên kết đến file gốc bằng đường dẫn tương đối. Tham chiếu file và tên lệnh đúng case để checkout Linux dùng được.

Khi thay đổi cấu hình agent, sửa nguồn trong .claude và kiểm tra sync. Khi cập nhật lệnh hoặc đổi tên file, rà các link và entry point bị tác động.

## Ngoại lệ và tự kiểm

Giữ README, AGENTS và các file discovery ở vị trí client hoặc checkout cần. Với tài liệu mới, chọn nơi sở hữu, duyệt tên và kiểm tra đường dẫn tới tài liệu đó.
