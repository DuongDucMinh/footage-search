---
name: diagram-design
description: Create or review a Mermaid diagram for footage-search data flow, ownership boundaries, evidence lookup, or indexing states.
---

# Sơ đồ kỹ thuật

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Sơ đồ kỹ thuật
    A["Câu hỏi mà sơ đồ cần trả lời"] --> B{"Cần thấy điều gì?"}
    B -->|Dữ liệu hoặc ranh giới| C["Flowchart"]
    B -->|Thứ tự gọi| D["Sequence diagram"]
    B -->|Chuyển trạng thái| E["State diagram"]
    C --> F["Đối chiếu tên, cạnh và nhánh với nguồn"]
    D --> F
    E --> F
    F --> G["Render và bàn giao sơ đồ"]
```

## Khi nào cần vẽ

Dùng khi thứ tự, ranh giới trách nhiệm hoặc trạng thái khó thấy trong mô tả. Xác định câu hỏi người đọc cần trả lời, mức chi tiết và đích hiển thị. Đọc `docs/architecture.md`, spec hoặc entry point sở hữu luồng.

## Chọn dạng

| Cần thấy | Dạng phù hợp | Điều cần ghi |
| --- | --- | --- |
| Dữ liệu đi qua đâu | Flowchart | Producer, consumer, chiều đọc/ghi và dữ liệu chính trên cạnh |
| Ai gọi ai theo thứ tự nào | Sequence | Participant, request/response, nhánh thiếu evidence, thao tác chờ nếu có |
| Job chuyển trạng thái thế nào | State diagram | Trạng thái đầu, sự kiện, chủ trạng thái, lỗi và retry |
| Ranh giới module cần đổi | Flowchart có nhóm | Hiện tại và đề xuất có nhãn rõ, đặt cạnh nhau khi giúp so sánh |

## Soạn sơ đồ

1. Dùng tên module và trường từ nguồn sở hữu. Gắn nhãn mô hình đề xuất và phần chưa được triển khai.
2. Với tra soát, đặt query trên đường đọc index. Chỉ dùng evidence từ quan sát khớp, ghi scope và offset khi cần giải thích mở đúng nguồn. Với luồng ingest/index, đặt bước phân tích và ghi dữ liệu tại chủ thể sở hữu.
3. Dùng ID ổn định, nhãn ngắn và chiều mũi tên rõ. Viết một hành động hoặc điều kiện trên mỗi cạnh quan trọng. Dùng tiêu đề và mô tả văn bản khi người đọc cần hiểu hình ngoài ngữ cảnh.
4. Kiểm tra mọi cạnh và nhánh với spec hoặc code. Render bằng môi trường đích hoặc công cụ có sẵn nếu có. Khi mới kiểm tra cú pháp hoặc đọc tay, ghi tình trạng render. Kiểm tra nối dòng, nhãn bị cắt và khả năng hiểu sơ đồ trong ngữ cảnh sẽ đọc.

## Bố cục và khả năng tiếp cận

Dùng nhãn ngắn, thứ tự đọc rõ và một kiểu hiển thị nhất quán. Với sơ đồ rộng, kiểm tra viewport hẹp hoặc chia theo câu hỏi. Thêm `accTitle` khi renderer hỗ trợ và giữ đoạn văn quanh hình đủ để người đọc hiểu luồng. Khi xuất hình, chỉ dùng định dạng người nhận cần.

## Tự kiểm và bàn giao

Trả sơ đồ Mermaid, một câu về điều nó giải thích, và link tới nguồn có ngữ nghĩa chi tiết. Ghi vị trí đã cập nhật nếu được giao lưu vào artifact hoặc repo.

[Mermaid Sequence](https://mermaid.js.org/syntax/sequenceDiagram.html), [Mastery of Mermaid](https://github.com/flatrick/agent-skills/blob/main/mastery-of-mermaid/SKILL.md).
