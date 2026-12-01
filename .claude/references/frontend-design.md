# Cách dùng design-taste-frontend trong footage-search

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Dùng design-taste-frontend trong footage-search
    A["Task thiết kế hoặc chỉnh giao diện thật"] --> B["Đọc spec, trạng thái UI và hệ thống thiết kế"]
    B --> C{"Cần thiết kế trực quan?"}
    C -->|Có| D["Dùng design-taste-frontend nếu client có"]
    C -->|Chỉ kiểm chứng hành vi| E["Dùng luồng UX và ca QA"]
    D --> F["Kiểm tra viewport, bàn phím và bằng chứng"]
    E --> F
    F --> G["Bàn giao ảnh hoặc quan sát đã kiểm chứng"]
```

## Khi nào dùng

Dùng cho nhiệm vụ thiết kế hay chỉnh UI có yêu cầu về trình bày. Khi phần việc tập trung vào trạng thái API, player hoặc kiểm chứng luồng, bắt đầu từ [trạng thái tra soát](search-ux.md) và [hướng dẫn kiểm tra trình duyệt](browser-mcp.md).

## Cách đọc và bàn giao

Mở bản skill đã cài trong client khi nhiệm vụ phù hợp. Dùng component và token hiện có, sau đó xác minh source, offset, keyboard, focus và trạng thái lỗi theo phần thay đổi. Khi chưa có UI chạy được, ghi rõ bằng chứng là wireframe hoặc đọc mã.

Đây là hướng dẫn sử dụng trong dự án cho gói ngoài. Phiên bản của gói được quản lý trong [skills-lock.json](../../skills-lock.json).
