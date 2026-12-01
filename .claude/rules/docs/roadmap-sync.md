---
description: Áp dụng khi cập nhật milestone và kế hoạch dự án.
paths:
  - "docs/project.md"
  - ".claude/plans/**"
---

# Trạng thái dự án

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Trạng thái dự án
    A["Có tiến độ mới hoặc thay đổi phạm vi"] --> B{"Có bằng chứng hoặc quyết định?"}
    B -->|Có| C["Cập nhật milestone trong docs/project.md"]
    B -->|Chưa| D["Ghi đề xuất hoặc việc đang làm trong plan"]
    C --> E["Dẫn revision, acceptance ID và kết quả"]
    D --> E
```

## Khi cập nhật

[Phạm vi dự án](../../../docs/project.md) giữ trạng thái milestone. Plan hoặc issue giữ tiến độ của task. Chỉ đổi milestone khi có bằng chứng đạt tiêu chí hoặc khi phạm vi được điều chỉnh.

Đánh dấu mock-up, đề xuất và kết quả đo theo trạng thái thực tế. Giữ acceptance ID ổn định để tìm lại kết quả kiểm tra theo phiên bản.

Khi chốt milestone từ một lượt kiểm tra, dẫn acceptance ID, revision và bằng chứng. Nếu chỉ có proof of concept hoặc fixture, ghi đúng giới hạn ở trạng thái hiện tại.

## Trước khi kết thúc

Đối chiếu milestone với spec và bằng chứng theo revision. Với một ý tưởng mới chưa chốt, ghi câu hỏi hoặc ứng viên trong nơi theo dõi phù hợp và giữ tình trạng là đề xuất.
