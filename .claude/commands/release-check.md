---
description: Đánh giá khả năng tái lập và mức sẵn sàng của build hoặc artifact.
argument-hint: "[revision, artifact và môi trường đích nếu có]"
disable-model-invocation: true
---

$ARGUMENTS

# Đánh giá sẵn sàng phát hành

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Đánh giá sẵn sàng phát hành
    A["Revision, artifact và đích"] --> B["Đối chiếu build, CI và QA"]
    B --> C["Xem migration và rollout nếu có"]
    C --> D{"Có vi phạm đã xác nhận?"}
    D -->|Có| E["Chưa sẵn sàng"]
    D -->|Không| F{"Đủ bằng chứng cho đích?"}
    F -->|Có| G["Sẵn sàng"]
    F -->|Chưa| H["Chưa đủ bằng chứng"]
```

## Khi nào gọi, đầu vào và đích

Xác định revision, artifact và môi trường. Giữ riêng các mục theo đích, chẳng hạn demo local hoặc một môi trường rollout đã có. Nếu thiếu mục ảnh hưởng kết luận, kiểm tra phần có thể rồi đánh dấu điều kiện còn thiếu.

## Kiểm tra

1. Dùng `.claude/references/release-readiness.md` cho build tái lập, truy vết artifact và CI. Ghi revision, định danh artifact khi có, build/smoke thực tế và sai khác giữa local với đích.
2. Đối chiếu trạng thái checks bắt buộc và kết luận QA theo revision được build. Lưu phần log đủ tái hiện cho check đỏ.
3. Với migration hoặc rollout, ghi tương thích dữ liệu, dấu hiệu dừng, phương án phục hồi và kiểm tra sau phục hồi. Dùng bằng chứng vận hành của SRE khi có.

## Kết luận và bàn giao

Trả `sẵn sàng`, `chưa sẵn sàng` hoặc `chưa đủ bằng chứng` theo đích. Nếu có vi phạm đã xác nhận, ghi nó trước cùng với phần kiểm tra còn thiếu. Với scaffold, ghi điều đã xác nhận về cấu hình và tình trạng artifact. Phạm vi command là đánh giá.
