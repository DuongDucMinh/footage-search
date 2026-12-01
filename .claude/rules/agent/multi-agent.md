---
description: Áp dụng khi giao việc qua nhiều phiên, agent hoặc worktree.
---

# Phối hợp qua nhiều phiên

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Phối hợp qua nhiều phiên
    A["Phần việc đã được giao phối hợp"] --> B{"Độc lập và rõ chủ file?"}
    B -->|Có| C["Giao phần riêng với cùng hợp đồng"]
    B -->|Có phụ thuộc| D["Chốt hợp đồng và làm theo thứ tự"]
    C --> E["Đối chiếu diff đã ghép"]
    D --> E
    E --> F["Chạy lại kiểm tra ở ranh giới"]
```

## Điều kiện điều phối

Khi được giao phối hợp, chốt phạm vi, revision, vùng file và đầu ra cho từng người. Giao phần độc lập song song khi phạm vi và đầu vào đã rõ. Chủ phiên đối chiếu kết luận với bản đã ghép, nhất là khi revision hoặc fixture đổi. Xem [quy trình](../../../docs/workflow.md).

Chỉ dẫn spec và hợp đồng chung trong mỗi lượt giao. Tách vùng sửa hoặc thứ tự tích hợp trước khi giao phần phụ thuộc. Sau khi ghép, chạy lại kiểm tra thuộc ranh giới hai phần việc.

Khi đã được giao phối hợp, mỗi lượt có một câu hỏi hoặc đầu ra riêng. Một người sở hữu mỗi vùng sửa ở một thời điểm. Chủ phiên chọn lượt kiểm chứng theo rủi ro và kiểm tra phạm vi diff trước khi tiếp nhận kết luận. Với phần phụ thuộc, chuyển hợp đồng hoặc bằng chứng trước khi giao lượt tiếp theo.

## Trước khi giao

Ghi revision, người sở hữu vùng sửa và câu hỏi cần trả lời. Nếu cùng sửa một file hoặc cần output từ lượt trước, làm theo thứ tự.
