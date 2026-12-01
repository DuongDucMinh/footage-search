---
description: Bổ sung thiết kế kiến trúc khi thay đổi hợp đồng, dữ liệu hoặc ranh giới module.
argument-hint: "[đường dẫn spec hoặc mục tiêu]"
disable-model-invocation: true
---

$ARGUMENTS

# Lập kế hoạch kiến trúc

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Lập kế hoạch kiến trúc
    A["Spec, diff hoặc mục tiêu"] --> B["Khảo sát hiện trạng"]
    B --> C["Xác định producer, consumer và dữ liệu cũ"]
    C --> D["So lựa chọn và xử lý lỗi"]
    D --> E["Chia lát cắt theo hợp đồng và phụ thuộc"]
    E --> F["Trả kế hoạch với cách nghiệm thu"]
```

## Vai trò và mục tiêu

Phân tích thiết kế để người triển khai chọn được ranh giới và cách kiểm chứng. Dùng các quyết định kiến trúc làm đầu vào cho kế hoạch đang có.

## Nội dung cần phân tích

Dùng khi cần phân tích hợp đồng, dữ liệu hoặc ranh giới module. Trong Codex Plan mode, bổ sung các quyết định kiến trúc vào kế hoạch đang lập. Dùng spec, diff hoặc mục tiêu được chỉ định. Xem `docs/architecture.md` và điểm vào hiện có. Nếu repo chỉ có scaffold, ghi rõ phần đã tồn tại và phần đề xuất. Khi một lựa chọn còn mở, ghi giả định và điều cần kiểm chứng.

## Phân tích và lập kế hoạch

1. Xác định hành vi và ranh giới bị tác động. Mô tả đường đọc/ghi, quyền sở hữu dữ liệu và trạng thái khi có lỗi. Đối chiếu caller, producer/consumer, dữ liệu cũ và cách chuyển tiếp khi đổi hợp đồng.
2. So các lựa chọn nếu khác nhau về chi phí, khả năng tương thích hoặc cách phục hồi. Ghi lựa chọn đề xuất, lý do và điều có thể đổi quyết định. Dùng `diagram-design` khi thứ tự hoặc ranh giới khó thấy bằng văn bản.
3. Chia thành lát cắt có thể kiểm chứng. Mỗi lát ghi phụ thuộc, chủ phần việc nếu có, module/file dự kiến, acceptance ID, entry point và lệnh hoặc phép kiểm tra. Ghi việc nào có thể chạy độc lập và hợp đồng nào phải chốt trước. Với stack chưa chốt, ghi cách chọn runner và fixture thay vì dự đoán lệnh.
4. Với dữ liệu thay đổi qua nhiều bước, nêu rollback/retry và dấu hiệu dữ liệu nhất quán. Ghi rủi ro còn mở, chủ quyết định nếu biết và phần có thể làm trước.

## Bàn giao

Trả `hiện trạng | thiết kế đề xuất | hợp đồng và đánh đổi | các bước và nghiệm thu | việc cần chốt`. Phạm vi là lập kế hoạch. Lưu ở đích được giao, hoặc trả trong chat khi chưa chỉ định.
