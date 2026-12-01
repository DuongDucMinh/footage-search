# Chọn lớp kiểm tra và kết luận QA

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Chọn lớp kiểm tra và kết luận QA
    A["Acceptance ID và ranh giới lỗi"] --> B["Chọn lớp kiểm tra"]
    B --> C["So kết quả với spec"]
    C --> D{"Có ca đỏ hoặc điều kiện thiếu?"}
    D -->|Có| E["Triage ca đỏ hoặc ghi điều kiện còn thiếu"]
    D -->|Không| F["Ghi ca đã đạt"]
    E --> G["Kết luận QA theo revision"]
    F --> G
```

Chọn lớp có thể bắt sai lệch đã nêu trong spec. Thêm lớp khi có rủi ro ở ranh giới khác.

| Lớp | Khi cần | Ca phù hợp |
| --- | --- | --- |
| Unit | Đổi phép đánh giá hay hàm thuần | Bảng chân trị có `unknown`, biên khoảng theo hợp đồng |
| Hợp đồng | Payload hoặc dữ liệu lưu đổi | Giữ scope, đơn vị offset và trạng thái sau serialize/deserialize |
| Integration | Phải phối hợp nhiều module hoặc kho dữ liệu | Lọc đúng source/run, rồi nhóm track và chọn evidence |
| E2E | Hành vi phụ thuộc hành trình qua UI | Search → mở đúng nguồn và offset → quay về kết quả |
| Smoke | Cần xác nhận checkout hoặc artifact có thể chạy | Một truy vấn fixture qua entry point thực tế ở đích đã giao |
| Khả năng chịu lỗi | Thay đổi retry, ghi dở hoặc chuyển run | Lỗi giữa các bước ghi, chạy lại, kiểm tra coverage và truy xuất evidence |
| Hiệu năng | Có mục tiêu đo và workload đã xác định | Ghi revision, dữ liệu, môi trường, thời lượng và phân vị áp dụng |

Với browser, xem [kiểm tra giao diện](browser-mcp.md). Với M1, chọn ca từ [spec 001](../../docs/specs/001-search-by-appearance.md).

## Khi check đỏ hoặc thiếu bằng chứng

- Lưu quan sát lần đầu. Chạy lại có kiểm soát để phân biệt tính lặp lại, điều kiện đua và lỗi môi trường.
- Ghi một kết luận hiện tại cho từng ca dưới dạng `lỗi sản phẩm`, `lỗi test/fixture`, `lỗi môi trường` hoặc `chưa xác định`. Đính kèm kỳ vọng, quan sát và điều kiện tái hiện. Với lỗi chập chờn, ghi số lần gặp và điều kiện mỗi lượt. Một lượt xanh sau lỗi vẫn cần giải thích.
- Giữ trạng thái nghiệm thu ở `chưa kiểm chứng` khi ca quan trọng chưa chạy được hoặc kỳ vọng chưa rõ. Với phát hiện từ đọc mã, ghi đoạn mã và hệ quả có thể suy ra.
- Với bàn giao release, ghi revision, mục bắt buộc và bằng chứng. Kết luận `không đạt` khi có tiêu chí bắt buộc bị vi phạm, `chưa kiểm chứng` khi thiếu bằng chứng và `đạt` khi các tiêu chí đã có bằng chứng cùng revision.

[Anthropic webapp-testing](https://github.com/anthropics/skills/blob/main/skills/webapp-testing/SKILL.md), [Playwright Best Practices](https://playwright.dev/docs/best-practices).
