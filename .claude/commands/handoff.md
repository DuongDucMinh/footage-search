---
description: Chuẩn bị hoặc tiếp quản bàn giao task, diff và bằng chứng.
argument-hint: "[task hoặc phạm vi]"
disable-model-invocation: true
---

$ARGUMENTS

# Giao hoặc nhận bàn giao

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Giao hoặc nhận bàn giao
    A["Task, diff hoặc ghi chú"] --> B{"Chế độ?"}
    B -->|Giao| C["Dùng context-handoff để thu bằng chứng"]
    B -->|Nhận| D["Dùng context-handoff để đối chiếu trạng thái"]
    C --> E["Trả hoặc lưu ghi chú vào đích đã giao"]
    D --> F["Tiếp tục phần việc đã giao"]
```

## Khi nào gọi và đầu vào

Chọn chế độ giao khi cần chuyển trạng thái task, hoặc nhận khi đầu vào chỉ định ghi chú cần tiếp quản. Dùng `.claude/skills/context-handoff/SKILL.md` làm quy trình chung cho cả hai chế độ. Nếu chưa chỉ định đích, trả bàn giao trong chat. Khi nhận, tiếp tục phần việc được giao sau khi xác nhận revision, phạm vi và các file cục bộ cần thiết.

## Đầu ra

Chế độ giao trả ghi chú gồm phạm vi, revision, bằng chứng và bước tiếp. Chế độ nhận báo phần trạng thái đã đối chiếu, phần thiếu hoặc đã cũ và kết quả của bước tiếp được giao.
