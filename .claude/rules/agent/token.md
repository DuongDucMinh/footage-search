---
description: Áp dụng khi chọn role, skill, playbook hoặc tài liệu để nạp vào context.
---

# Chọn tài liệu theo nhiệm vụ

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Chọn tài liệu theo nhiệm vụ
    A["Yêu cầu hiện tại"] --> B["Mở spec và file sở hữu hành vi"]
    B --> C{"Cần quy trình chuyên biệt?"}
    C -->|Có| D["Chọn một role hoặc skill phù hợp"]
    C -->|Chưa| F["Làm theo thông tin đã có"]
    D --> E["Đọc đúng phần reference cần dùng"]
    E --> F
    F --> G["Bàn giao quyết định và link bằng chứng"]
```

## Chọn nội dung cần nạp

Bắt đầu từ yêu cầu, spec và file sở hữu hành vi. Khi dùng role hoặc skill, chỉ mở reference phục vụ quyết định hiện tại. Đọc phần liên quan trước, rồi dẫn link hoặc trích đoạn đủ tái hiện khi bàn giao. Nếu một workflow đã có ở skill hoặc reference, dẫn đến bản đó khi bổ sung role hoặc command.

Giữ phần áp dụng cho mọi task trong AGENTS.md. Đặt workflow có điều kiện trong skill, chi tiết dùng chung trong reference. Khi sửa nội dung trùng, giữ một nguồn sở hữu và dùng đường dẫn từ các điểm vào.

## Kiểm tra trước khi bàn giao

Giữ kết luận có căn cứ từ lệnh hoặc nguồn. Dẫn đường dẫn tới bằng chứng, nêu phần chưa xác minh và để chi tiết dài ở tài liệu sở hữu.
