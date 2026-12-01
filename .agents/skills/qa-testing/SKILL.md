---
name: qa-testing
description: Design or run footage-search acceptance and regression tests for temporal matching, unknown attributes, coverage, track isolation, and evidence playback.
---

# Kiểm thử hành vi tra soát

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Kiểm thử hành vi tra soát
    A["Spec và acceptance ID"] --> B["Chọn lớp và runner từ repo"]
    B --> C["Dựng cặp fixture khác đúng một biến"]
    C --> D{"Có runner và entry point?"}
    D -->|Chưa| E["Bàn giao ma trận chưa chạy"]
    D -->|Có| F["Xác nhận kết quả, scope và evidence"]
    F --> G{"Có ca đỏ?"}
    G -->|Có| H["Triage và lưu bằng chứng"]
    G -->|Không| I["Ghi kết quả theo revision"]
    H --> I
```

## Khi nào dùng

Dùng khi đầu ra cần là fixture, ma trận nghiệm thu hoặc kết quả chạy test cho search/evidence. Với review cả diff, dùng `verify-change`.

## Định tuyến, lớp test và đầu vào

Xác định spec, acceptance ID hoặc triệu chứng, revision và việc cần làm là thiết kế, viết hay chạy test. Lấy runner từ README, manifest hoặc CI. Chọn lớp có thể quan sát sai lệch và tra `.claude/references/quality-verification.md` nếu cần chọn giữa unit, contract, integration, E2E, smoke, khả năng chịu lỗi và hiệu năng.

## Quy trình

1. **Chốt kỳ vọng.** Đọc spec trước test hiện có. Ghi kết quả, scope và evidence cần xác nhận. Với hành vi chưa có tiêu chí, đánh dấu giả định ảnh hưởng kết luận.
2. **Chuẩn bị đối chứng.** Dùng fixture giả lập, tách trạng thái giữa các ca và giữ nguyên các biến không liên quan. Với hồi quy, khi có runner và baseline phù hợp, xác nhận ca thất bại vì hành vi cũ trước khi dùng nó để chứng minh bản sửa.
3. **Chạy đúng lớp.** Unit phù hợp cho phép đánh giá. Qua API hoặc kho dữ liệu khi cần kiểm tra serialization, lọc hoặc nhóm. Qua player khi cần xác nhận nguồn, offset và hành vi sau seek. Đọc `.claude/references/browser-mcp.md` khi có UI chạy được.
4. **Xác nhận các trường quyết định.** Assertion kiểm tra match hoặc trạng thái, scope và evidence. Với cùng track có nhiều mốc hợp lệ, dùng kỳ vọng theo spec. Ví dụ AC-01 chấp nhận mốc 6 s, 8 s hoặc cả hai.
5. **Triage ca đỏ.** Giữ kết quả đầu tiên, ghi một kết luận hiện tại và căn cứ theo `.claude/references/quality-verification.md`. Khi có bản sửa, chạy lại ca trọng yếu trên revision mới.

## Ca đối chứng cho spec 001

| ID | Điều cần phân biệt | Assertion chính |
| --- | --- | --- |
| AC-01, AC-02 | Đồng thời so với cùng track nhưng rời mốc | Chỉ ca đồng thời cho match, evidence thuộc mốc khớp |
| AC-03 | Thuộc tính thiếu bằng chứng do che khuất | Kết quả thiếu bằng chứng, giữ ý nghĩa `unknown` |
| AC-04, AC-05 | Cùng quan sát không khớp, đổi coverage đủ sang một phần | Trạng thái hoặc thông báo phản ánh phạm vi đã phân tích |
| AC-06 | Cùng tracker ID ở nguồn khác, evidence ID và mốc phân biệt được | Kết quả lọc đúng nguồn. Chỉ thêm ca tách run khi hợp đồng liên quan |

Với khoảng thời gian, kiểm tra đơn vị, mốc tham chiếu và quy ước biên theo `.claude/references/timeline-evidence.md`. Với playback, chờ trạng thái media sau seek và đối chiếu nguồn/mốc thực tế.

## Dấu hiệu cần xem lại

Test xanh cần được xem lại nếu assertion chỉ đếm kết quả mà chưa kiểm tra bằng chứng, nếu fixture dùng hai ID đã hợp nhất sẵn, hoặc nếu một lần retry che mất lỗi đầu tiên. Với ví dụ rời mốc, thay đổi thời điểm của đúng một thuộc tính để chắc rằng fixture thực sự phân biệt hai cách đánh giá.

## Kết luận chất lượng và phối hợp

Trả `ID | fixture | kỳ vọng | quan sát | lệnh | trạng thái`, cùng revision và môi trường. Dùng `đạt`, `không đạt` hoặc `chưa kiểm chứng`. Khi chưa có runner hoặc entry point, trả ma trận có thể triển khai và nêu điều kiện còn thiếu.

Khi bàn giao cho QA hoặc DevOps, ghi revision, ca bắt buộc và lỗi mở. `Không đạt` khi có vi phạm đã xác nhận. `Chưa kiểm chứng` khi ca bắt buộc còn thiếu bằng chứng. Chuyển câu hỏi về kỳ vọng cho Project Manager và lỗi có ca tái hiện cho người sở hữu hành vi.

## Khi hoàn thành

Mỗi ca trong phạm vi có trạng thái và căn cứ. Với phần chưa chạy, đã nêu fixture, assertion và điều kiện để chạy tiếp.

[Spec 001](../../../docs/specs/001-search-by-appearance.md), [Superpowers TDD](https://github.com/obra/superpowers/blob/main/skills/test-driven-development/SKILL.md), [Playwright Best Practices](https://playwright.dev/docs/best-practices).
