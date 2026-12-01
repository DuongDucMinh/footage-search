---
name: verify-change
description: Verify a footage-search diff or completed task against its spec, acceptance IDs, and evidence on the current revision.
---

# Kiểm chứng thay đổi

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Kiểm chứng thay đổi
    A["Diff, PR hoặc task"] --> B["Chốt revision và kỳ vọng"]
    B --> C["Tìm thay đổi ở caller và hợp đồng"]
    C --> D["Xác minh bằng code hoặc ca tái hiện"]
    D --> E["Lọc mục trùng và xếp theo tác động"]
    E --> F["Kết luận spec và chất lượng triển khai"]
    F --> G["Ghi phần chưa kiểm chứng"]
```

## Khi nào dùng

Dùng khi cần kết luận theo spec hoặc acceptance ID của footage-search. Trong Codex, dùng `/review` cho review code chung. Khi cần review code theo spec, có thể chọn Custom review instructions và nêu acceptance ID cùng tiêu chí dưới đây. Dùng lại phát hiện đã có nếu chúng áp dụng đúng phạm vi và revision. Chạy kiểm tra bổ sung cho phần nghiệm thu còn thiếu. Với việc chỉ thiết kế hoặc chạy fixture, dùng `qa-testing`. Trong lượt review, giữ working tree nguyên trạng.

## Chốt đối tượng review

| Đầu vào | Bằng chứng cần lấy |
| --- | --- |
| Working tree | `git status --short`, `git diff`, `git diff --cached` và file mới liên quan |
| Revision hoặc khoảng commit | Xác định base/head và cách so sánh phù hợp với yêu cầu |
| PR | Xác định base/head và tình trạng kiểm tra trên head đang xem |
| Task hoặc spec | Tìm phần triển khai và acceptance ID; ghi rõ phạm vi nếu chưa có diff |

Ghi revision, phạm vi và hành vi dự kiến trước khi đánh giá. Kiểm tra file do generator quản lý cùng bản gốc và lệnh kiểm tra tương ứng nếu cấu hình thay đổi.

## Review theo tác động

1. **Tìm.** Lần từ entry point qua nơi sở hữu hành vi, caller và dữ liệu cũ bị tác động. Ưu tiên ranh giới đổi hợp đồng, xử lý lỗi, retry và bằng chứng. Với tài liệu, kiểm tra chỉ dẫn có chạy được, link nội bộ và whitespace.
2. **Xác minh.** Với mỗi phát hiện, xác định đường dẫn hoặc phép tái hiện, điều kiện xảy ra, kỳ vọng và quan sát. Dùng lệnh trong repo. Với query/evidence, đọc `.claude/skills/qa-testing/SKILL.md` để chọn ca phân biệt.
3. **Lọc.** Gộp phát hiện cùng nguyên nhân. Đưa giả thuyết chưa đủ dữ kiện vào phần chưa kiểm chứng. Tách lỗi do thay đổi với lỗi tồn tại trước đó khi có căn cứ so sánh.
4. **Xếp thứ tự.** Đưa lỗi làm sai kết quả, scope hoặc evidence và lỗi chặn nghiệm thu lên trước. Nêu ảnh hưởng đến người dùng hoặc caller để người đọc hiểu mức độ.

## Phạm vi và số lượt review

Chọn độ sâu theo rủi ro. Với sửa tài liệu, tập trung link, lệnh và hướng dẫn bị tác động. Với hợp đồng, xem producer/consumer và dữ liệu cũ. Với release, đối chiếu đích và artifact. Chỉ review lại sau khi diff, bằng chứng hoặc phạm vi đã đổi. Ghi phần còn mở nếu thiếu điều kiện để xác minh thêm.

## Đầu ra

Với thay đổi có rủi ro qua hợp đồng hoặc cần kiểm chứng độc lập, ghi hai kết luận trên cùng diff:

- **Tuân thủ spec.** Đối chiếu hành vi qua acceptance ID và fixture, gồm ca biên có thể đổi kết quả.
- **Chất lượng triển khai.** Kiểm tra caller, dữ liệu cũ, lỗi, retry và độ rõ của phép kiểm tra tương ứng với rủi ro.

Một lượt review có thể trả cả hai kết luận. Sau khi ghép nhiều lát cắt, kiểm tra thêm các ranh giới chỉ xuất hiện trên diff tích hợp.

- Phát hiện có căn cứ theo mức ảnh hưởng, kèm file/dòng hoặc bước tái hiện, kỳ vọng, quan sát và hậu quả. Nếu chưa tìm thấy lỗi, nêu phạm vi kiểm tra.
- Kết quả theo acceptance ID với trạng thái `đạt`, `không đạt` hoặc `chưa kiểm chứng`. Ghi lệnh, revision, fixture/môi trường nếu có và căn cứ khi chỉ đọc mã.
- Điều kiện còn thiếu để kết luận. Nếu có bản cập nhật, kiểm tra lại ca bị tác động trên revision mới.

Khi task yêu cầu đánh giá phát hành, đối chiếu thêm `.claude/references/release-readiness.md` cho artifact và môi trường đích.

[Google Engineering Practices](https://google.github.io/eng-practices/review/reviewer/looking-for.html), [Superpowers Verification Before Completion](https://github.com/obra/superpowers/blob/main/skills/verification-before-completion/SKILL.md).
