# Review theo hai góc nhìn

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Review theo hai góc nhìn
    A["Scope và revision chung"] --> B["Review hành vi và evidence"]
    A --> C["Review chất lượng và kiểm thử"]
    B --> D["Chủ phiên đối chiếu với diff"]
    C --> D
    D --> E{"Nhánh thiếu kết quả?"}
    E -->|Có| F["Ghi phần chưa kiểm chứng"]
    E -->|Đủ| G["Tổng hợp kết luận theo hai trục"]
    F --> G
```

## Khi nào dùng

Dùng [`/review-thay-doi`](review-thay-doi.js) trong Claude Code có Dynamic Workflows khi diff cần hai lượt đọc độc lập. Một lượt kiểm tra hành vi và evidence, lượt kia kiểm tra chất lượng triển khai, độ phủ test và tài liệu. Với diff nhỏ hoặc client khác, dùng `verify-change`.

## Đầu vào

Nhận mô tả phạm vi dạng chuỗi hoặc object có `scope` và `revision` tùy chọn. Với thay đổi chưa commit, nêu staged, unstaged và file mới cần review. Nếu base/head đã biết, ghi rõ trong phạm vi. Ví dụ đối tượng JSON:

```json
{"scope":"Kiểm tra thay đổi ở docs/ và .claude/","revision":"HEAD và working tree"}
```

Khi thiếu phạm vi, workflow dùng working tree. Hai lượt nhận cùng phạm vi và chỉ dẫn biết revision thực tế nào họ đã xem. Với working tree đang thay đổi, đối chiếu diff tại lúc tổng hợp trước khi dùng kết luận.

## Đầu ra và xử lý lỗi

Mỗi nhánh trả nhãn, trạng thái và báo cáo. Nếu nhánh không trả báo cáo hoặc chỉ trả văn bản trắng, xem phần đó là chưa kiểm chứng. Chủ phiên đối chiếu phát hiện với diff, gộp mục cùng nguyên nhân và xếp theo tác động. Ghi riêng kết luận theo spec và theo chất lượng triển khai trước khi tổng hợp. Khi cần làm tiếp, kiểm tra đúng phần bị thiếu hoặc bị tác động.

Hai lượt dùng chỉ dẫn review chỉ đọc. Quyền thực thi đến từ client và cấu hình đang dùng. Kiểm tra luồng trên Claude Code có workflow capability. Có thể kiểm tra logic chuẩn hóa đầu vào và phản hồi bằng harness giả lập trước khi chạy client.

[Claude Dynamic Workflows](https://code.claude.com/docs/en/workflows), [Anthropic Code Review](https://claude.com/resources/articles/code-review).
