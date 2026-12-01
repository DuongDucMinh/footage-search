---
description: Áp dụng khi đặt tên trường, kiểu hoặc khóa đi qua code và test.
paths:
  - "src/**"
  - "tests/**"
---

# Tên dữ liệu có ngữ nghĩa

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Tên dữ liệu có ngữ nghĩa
    A["Tên trường, kiểu hoặc khóa"] --> B["Tra quy ước và hợp đồng hiện có"]
    B --> C{"Liên quan thời gian hoặc scope?"}
    C -->|Thời gian| D["Ghi đơn vị và mốc tham chiếu"]
    C -->|Scope| E["Giữ source, run, track và evidence nhất quán"]
    C -->|Khác| F["Dùng từ vựng của module"]
    D --> G["Kiểm tra producer và consumer"]
    E --> G
    F --> G
```

## Tên trường và scope

Theo quy ước của stack và module hiện hành. Với thời gian, tên trường hoặc kiểu phải thể hiện đơn vị và mốc tham chiếu. Chẳng hạn `offset_ms` là số mili-giây từ đầu video, còn `recorded_at` là thời điểm trên đồng hồ.

Giữ từ vựng `source_id`, `run_id`, `track_id` và `evidence_id` nhất quán trong hợp đồng liên module. Giữ giá trị `unknown` qua điều kiện tra cứu, serialization và UI nếu liên quan. Xem [timeline và evidence](../../references/timeline-evidence.md).

Dùng tên trường phân biệt offset trong video với đồng hồ hoặc thời lượng. Khi API đã có tên và đơn vị, đổi theo hợp đồng có xét consumer và dữ liệu cũ.

## Khi đổi hợp đồng

Tra call site, payload cũ, fixture và nơi giải mã dữ liệu. Với cache, bảng lưu hoặc event chỉ áp dụng quy ước của stack khi chúng đã tồn tại và tên đi qua ranh giới thật.
