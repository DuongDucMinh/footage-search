# Kiểm tra giao diện trong trình duyệt

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Kiểm tra giao diện trong trình duyệt
    A["Lệnh chạy repo và fixture có đáp án"] --> B{"Có app và browser hợp lệ?"}
    B -->|Có| C["Chọn tab được giao và mở UI"]
    B -->|Chưa| D["Ghi phần chưa kiểm chứng"]
    C --> E["Tìm kiếm và mở evidence"]
    E --> F["Chờ seek rồi đối chiếu source và offset"]
    F --> G["Ghi quan sát và bước tái hiện"]
```

Dùng khi có UI chạy được và ca nghiệm thu cần kiểm tra query, trạng thái kết quả hoặc mở evidence. Repo chưa khai báo MCP server.

1. Lấy lệnh chạy và URL từ repo. Khởi động bằng fixture giả lập, đợi đúng trang sẵn sàng rồi mở trình duyệt. Dùng công cụ browser đang có hoặc runner Playwright đã được project cấu hình.
2. Chọn fixture có nguồn và offset biết trước. Thao tác từ UI như người dùng. Dùng label/role ổn định cho automation khi có thể và kiểm tra cả trạng thái cuối của player hoặc thông báo lỗi.
3. Ghi URL hoặc route, fixture, bước tái hiện, kỳ vọng và quan sát. Giữ ảnh chụp, console và log cần thiết ở nơi phù hợp. Khi trình duyệt hoặc app chưa có, ghi rõ phần chưa chạy.
4. Khi cần cấu hình Playwright MCP, xem hướng dẫn chính thức của client, chọn scope phù hợp và kiểm tra phiên bản trước khi đưa vào cấu hình. Giữ thông tin xác thực ngoài repo.

[Anthropic webapp-testing](https://github.com/anthropics/skills/blob/main/skills/webapp-testing/SKILL.md), [OpenAI frontend-testing-debugging](https://github.com/openai/plugins/blob/main/plugins/build-web-apps/skills/frontend-testing-debugging/SKILL.md), [Microsoft Playwright MCP](https://github.com/microsoft/playwright-mcp).

Khi làm việc trong browser người dùng đang mở, giới hạn thao tác ở tab được giao hoặc một tab riêng. Với lỗi tái hiện qua playback, chờ tín hiệu media đã seek rồi đối chiếu source và offset. Nếu chỉ quan sát từ ảnh, ghi riêng các kiểm tra cần tương tác như keyboard, focus và trạng thái player.
