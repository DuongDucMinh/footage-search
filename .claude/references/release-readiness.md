# Tái lập build và đánh giá release

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Tái lập build và đánh giá release
    A["Đích và revision"] --> B["Đối chiếu đầu vào build và artifact"]
    B --> C["Kiểm tra run, job, smoke và QA"]
    C --> D{"Có migration hoặc rollout?"}
    D -->|Có| E["Đối chiếu tương thích và recovery"]
    D -->|Không| F["Ghi kết luận và mục còn thiếu"]
    E --> F
```

Dùng khi có revision và cần kiểm tra build, CI hoặc bàn giao artifact. Chọn các hàng liên quan đến đích phát hành thực tế.

| Hạng mục | Bằng chứng cần có |
| --- | --- |
| Đầu vào | Revision, trạng thái working tree nếu build từ local, phiên bản toolchain, lockfile hoặc image, cấu hình có thể chia sẻ |
| Build và artifact | Lệnh build thật, kết quả, định danh artifact hoặc hash khi có gói chuyển giao, lệnh chạy từ gói đó |
| CI và nghiệm thu | Bộ checks cần cho đích, kết luận QA và trạng thái theo cùng revision, job lỗi đầu tiên và dấu hiệu tái lập nếu có lỗi |
| Dữ liệu trong gói | Fixture có thể dùng, media hoặc model weights chỉ khi thuộc phạm vi gói đã duyệt, secret được tham chiếu qua môi trường |
| Tương thích | Kiểm tra schema, dữ liệu cũ và các consumer còn dùng phiên bản trước khi có thay đổi liên quan |
| Rollout và recovery | Đích triển khai, tag/digest hoặc định danh bất biến của artifact, kiểm tra sức khỏe sau chuyển phiên bản, tín hiệu dừng, revision phục hồi và cách xác minh dữ liệu nhất quán |

Một build local sạch có thể đủ cho bàn giao demo nếu phù hợp yêu cầu. Ghi riêng các kiểm tra chỉ có thể chạy ở môi trường đích. Khi có lỗi CI, lưu phần log đủ để xác định bước lỗi và điều kiện chạy trước khi đề xuất thay đổi. [OpenAI gh-fix-ci](https://github.com/openai/skills/tree/main/skills/.curated/gh-fix-ci), [Google SRE Release Engineering](https://sre.google/sre-book/release-engineering/).

## Điều tra CI và xác nhận release

1. Mở check theo revision. Ghi run ID, job, matrix và attempt. Đọc bước lỗi có nguyên nhân đầu tiên, cùng lệnh, exit code và vài dòng log đủ để tái hiện. Phân biệt lỗi song hành hoặc hủy do job trước. Với GitHub Actions, có thể xem bằng `gh pr checks` và `gh run view --job <job-id> --log-failed` khi quyền đọc có sẵn. [GitHub CLI](https://cli.github.com/manual/gh_run_view).
2. Đối chiếu local theo lockfile, toolchain, OS/image, biến cấu hình có liên quan và fixture. Nếu chỉ chạy được một phần, ghi điều khác biệt. Liên kết lần chạy lại với revision và attempt tương ứng.
3. Chốt từng check bắt buộc tại đích bằng artifact cụ thể. Thiếu revision, hash nếu đích yêu cầu, check hoặc bằng chứng smoke thì ghi điều kiện còn thiếu. Khi migration đã thay đổi dữ liệu, đánh giá riêng khả năng khôi phục dữ liệu và phiên bản chương trình.
