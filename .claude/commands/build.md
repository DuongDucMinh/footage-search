---
description: Triển khai một hạng mục đã có mục tiêu và phạm vi rõ.
argument-hint: "[spec, task hoặc acceptance ID]"
disable-model-invocation: true
---

$ARGUMENTS

# Triển khai một lát cắt

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Triển khai một lát cắt
    A["Plan, task hoặc acceptance ID"] --> B{"Phạm vi đủ rõ?"}
    B -->|Còn điểm mở| C["Làm phần độc lập và ghi quyết định còn mở"]
    B -->|Có| D["Triển khai qua entry point"]
    C --> E
    D --> E["Chạy kiểm tra phù hợp"]
    E --> F["Bàn giao diff và bằng chứng"]
```

## 1. Discovery theo phạm vi

Dùng plan đã chốt nếu có. Giữ phạm vi và thứ tự trong plan khi chủ phiên tiếp tục triển khai từ Codex Plan mode. Lấy mục tiêu và acceptance ID từ đầu vào hoặc task đang làm. Kiểm tra staged, unstaged và file mới liên quan trước khi sửa. Đọc mã, spec, runner và test sở hữu hành vi. Nếu còn lựa chọn làm đổi lớn hành vi hoặc stack, ghi quyết định cần chốt và tiếp tục phần độc lập.

## 2. Triển khai và kiểm tra

1. Xác định entry point, nơi sở hữu hành vi, caller và fixture. Khi sửa lỗi hoặc đổi hợp đồng, đọc `.claude/references/implementation.md` theo tình huống.
2. Sửa trong lát cắt đã giao. Khi repo chưa có entry point cho task, chọn đường chạy nhỏ bằng fixture giả lập. Khi đổi hành vi hoặc hợp đồng, cập nhật spec và kiến trúc có liên quan theo quy tắc dự án.
3. Chạy kiểm tra gần thay đổi và qua đường chạy thực tế có liên quan. Ghi kết quả theo acceptance ID. Với entry point mới, chỉ ghi câu lệnh vào README sau khi kiểm tra chạy được.
4. Xem lại phạm vi diff và phần còn thiếu. Nếu kiểm tra lỗi, cô lập nguyên nhân, xử lý phần thuộc task và chạy lại ca chịu tác động.

## Phạm vi thực thi

Khi đầu vào chỉ yêu cầu lập kế hoạch, trả kế hoạch. Khi được giao triển khai, giữ diff trong lát cắt và cập nhật tài liệu sở hữu hành vi hoặc hợp đồng bị đổi. Với task có đủ thông tin, tiếp tục qua bước kiểm tra.

## 3. Bàn giao

Khi task được chia giữa nhiều người, giữ đúng vùng file và ghi phụ thuộc đã chốt. Với thay đổi có rủi ro cần review, chuyển cùng spec, diff và bằng chứng cho lượt kiểm chứng để đối chiếu cả spec lẫn chất lượng triển khai.

Trả hành vi đã đổi hoặc nguyên nhân lỗi, file chính, revision/phạm vi diff, lệnh và kết quả, cùng phần chưa kiểm chứng để QA có thể tiếp tục.
