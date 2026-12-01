---
name: context-handoff
description: Prepare or resume a footage-search handoff with verified Git state, acceptance evidence, and the next executable step.
---

# Bàn giao ngữ cảnh

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Bàn giao ngữ cảnh
    A{"Giao hay nhận?"}
    A -->|Giao| B["Xác nhận revision, diff và file mới"]
    B --> C["Ghi quyết định, test và bước tiếp theo"]
    C --> D["Ghi chú bàn giao"]
    A -->|Nhận| E["Đối chiếu ghi chú với working tree"]
    E --> F{"Điều kiện kiểm tra đã đổi?"}
    F -->|Có| G["Chạy lại ca bị tác động"]
    F -->|Còn khớp| H["Thực hiện bước đã giao"]
    G --> H
```

## Chọn chế độ

Chọn **giao** khi cần ghi lại trạng thái cho phiên sau. Chọn **nhận** khi người dùng đưa ghi chú, task hoặc revision cần tiếp tục. Với câu hỏi trạng thái trong cùng phiên, tóm tắt trực tiếp theo yêu cầu. Trong Codex, dùng `/compact` khi mục tiêu là giảm context của phiên đang chạy. Dùng handoff này khi cần người hoặc phiên khác tiếp quản revision, diff và bằng chứng kiểm tra.

## Giao

1. Xác nhận nhánh, HEAD và `git status --short`. Với working tree đang làm, ghi file staged, unstaged và file mới liên quan, cùng nơi có thể lấy chúng khi đổi máy hoặc worktree.
2. Dẫn spec, plan hoặc issue sở hữu nội dung. Ghi quyết định, lý do và giả định có thể đổi việc tiếp theo. Dẫn đường đến diff, fixture hoặc log cần đọc. Giữ media thật, thông tin nhận dạng và secrets ngoài ghi chú.
3. Ghi bằng chứng theo acceptance ID nếu có. Mỗi mục cần revision/phạm vi, lệnh, fixture hoặc môi trường, kết quả và phân biệt phần đã chạy với kết quả chỉ đọc mã. Nếu đang theo test-first, ghi ca đã đỏ hay xanh và lệnh tiếp theo có thể chạy.
4. Chốt việc kế tiếp với điểm bắt đầu, đầu vào và dấu hiệu hoàn thành. Với blocker, ghi bằng chứng và điều kiện cần để gỡ. Mặc định trả trong chat. Khi được yêu cầu lưu, dùng đích được giao và [mẫu task](../../../docs/templates/task.md).

## Nhận

1. Đọc ghi chú và tài liệu được dẫn. Đối chiếu nhánh, HEAD, working tree, scope, file mới, spec và runner trước khi dùng lại kết quả từ phiên cũ.
2. Nếu revision, fixture hoặc môi trường khác, chỉ dùng lại kết luận cho phần vẫn có cùng điều kiện. Chạy lại ca chịu ảnh hưởng. Khi thiếu diff, chỉ ra file hoặc revision còn thiếu và tiếp tục phần có đầu vào.
3. Xác nhận bước tiếp theo phù hợp với yêu cầu hiện tại, sau đó thực hiện phần đã được giao. Dùng kết quả mới để cập nhật handoff khi có yêu cầu.

## Khi đang làm test-first

Ghi acceptance ID, ca đang đỏ hoặc xanh, lệnh chạy và lý do nếu lỗi đến từ thiết lập. Người nhận đối chiếu lại revision và fixture trước khi tiếp tục bước đỏ, xanh hoặc refactor.

## Khi dùng tính năng tiếp tục của client

Có thể dùng tính năng tiếp tục hoặc nén một chat để giữ mạch làm việc. Nếu đổi worktree, máy hoặc client, kiểm tra lại khả năng truy cập diff, fixture và log theo đường dẫn đã ghi.

## Dạng đầu ra

`Mục tiêu và phạm vi → trạng thái Git → quyết định → bảng kiểm tra → phần còn thiếu → bước tiếp theo`. Với task đang dở, bảo đảm ghi chú đủ để phiên mới xác định trạng thái thật từ repo.

[Quy trình dự án](../../../docs/workflow.md), [Handoff trên skills.sh](https://www.skills.sh/jcottam/agent-resources/handoff).
