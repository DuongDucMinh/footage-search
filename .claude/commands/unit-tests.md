---
description: Thiết kế, viết hoặc chạy unit test cho hành vi được chỉ định.
argument-hint: "[spec, acceptance ID hoặc phạm vi test]"
disable-model-invocation: true
---

$ARGUMENTS

# Thiết kế, viết hoặc chạy unit test

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Thiết kế, viết hoặc chạy unit test
    A["Hành vi và phạm vi test"] --> B{"Lỗi quan sát được ở unit?"}
    B -->|Ở ranh giới khác| C["Chỉ ra lớp test phù hợp"]
    B -->|Có| D["Chọn runner và dữ liệu đối chứng"]
    D --> E{"Có runner?"}
    E -->|Có| F["Viết hoặc chạy ca theo task"]
    E -->|Chưa| G["Trả ca chưa kiểm chứng"]
    F --> H["Ghi lệnh và kết quả"]
```

## Khi nào gọi và định tuyến

Lấy unit hoặc acceptance ID từ yêu cầu. Xác định rõ lượt gọi cần thiết kế, viết hay chạy test. Lấy runner, quy ước và lệnh từ repo. Nếu lỗi nằm ở ranh giới API, lưu trữ hoặc player, mô tả ca cần có ở lớp phù hợp. Đọc `.claude/references/quality-verification.md` và `qa-testing` khi liên quan đến tra soát.

## Quy trình

1. Viết kết quả dự kiến theo thiết lập, hành động và kết quả. Chọn ca thường, ca biên và hồi quy có căn cứ. Với cùng hành vi và nhiều bộ dữ liệu, dùng dạng bảng nếu runner hỗ trợ.
2. Giữ thiết lập độc lập. Dùng đồng hồ hoặc dependency giả khi cần kiểm soát đầu vào. Giữ assertion ở ranh giới hành vi để còn hữu ích khi refactor.
3. Với bug đã xác định, dùng bản cũ nếu có để kiểm chứng ca đỏ vì đúng nguyên nhân. Chạy kiểm tra được giao trên revision hiện tại và đọc lỗi hoặc trường hợp bỏ qua. Dùng coverage để tìm nhánh chưa kiểm tra khi repo có công cụ và task cần.
4. Khi chưa có runner, trả ca, fixture và kỳ vọng ở trạng thái `chưa kiểm chứng`. Khi cần thêm lớp test, nêu ranh giới và assertion dành cho lớp đó.

## Ca kiểm thử và coverage

Bao phủ ca thường, biên có trong hợp đồng và hồi quy có bằng chứng. Với thay đổi timeline, chọn ca kiểm tra cùng mốc, mốc rời hoặc thuộc tính `unknown` theo hành vi của unit. Coverage giúp tìm nhánh bỏ sót. Mỗi ca vẫn cần assertion có thể sai khi hành vi đổi.

## Test doubles và sai lầm cần tránh

Dùng fake clock, stub hoặc fixture nếu cần cố định đầu vào của một unit. Khi lỗi phụ thuộc serialization, tích hợp hoặc seek, chọn thêm lớp kiểm tra thấy được ranh giới đó. Đọc runner, cách đặt tên và quy ước setup từ suite hiện có. Tránh test phụ thuộc thứ tự chạy hoặc chỉ xác nhận mock được gọi trong khi đầu ra mới là tiêu chí.

## Checklist và đầu ra

Trả unit/lớp test, Given/When/Then hoặc bảng case, acceptance ID nếu có, lệnh, quan sát và việc còn thiếu.
