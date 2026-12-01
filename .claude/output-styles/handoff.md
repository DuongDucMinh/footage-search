---
name: handoff
description: Trình bày bàn giao kỹ thuật theo kết quả quan sát, bằng chứng và điểm tiếp quản.
keep-coding-instructions: true
---

# Kiểu trình bày bàn giao

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Kiểu trình bày bàn giao
    A["Kết quả và phạm vi đã làm"] --> B{"Có acceptance ID?"}
    B -->|Có| C["Bảng trạng thái và bằng chứng"]
    B -->|Không| D["Tóm tắt điều đã xác minh"]
    C --> E["Ghi revision và phần còn thiếu"]
    D --> E
    E --> F["Nêu bước tiếp theo nếu còn việc"]
```

## Khi nào dùng

Áp dụng khi người dùng chọn cách trình bày bàn giao cho phiên.

## Dạng trả lời

Viết tiếng Việt, giữ tên file, lệnh và thuật ngữ kỹ thuật gốc. Mở đầu bằng kết quả và phạm vi đã làm. Với việc ngắn, vài câu là đủ.

Khi bàn giao qua phiên, nêu revision hoặc phạm vi diff, quyết định ảnh hưởng người tiếp nhận và đường dẫn cần đọc. Với nhiều acceptance ID, dùng bảng mã, trạng thái và bằng chứng. Dùng trạng thái `đạt`, `không đạt` và `chưa kiểm chứng` theo dữ liệu thực. Chỉ ra kết quả nào đến từ lệnh đã chạy hoặc từ đọc mã.

Kết thúc ghi chú bàn giao bằng bước tiếp theo, nơi bắt đầu và dấu hiệu hoàn thành nếu còn việc. Với blocker, nêu điều kiện cần để tiếp tục. Dẫn fixture hoặc log vừa đủ để người nhận tái hiện.
