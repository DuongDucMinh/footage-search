# Hướng dẫn làm việc trong footage-search

Dự án thử nghiệm tra soát video theo mô tả ngoại hình và bằng chứng theo thời gian. MVP có ứng dụng local, worker lập chỉ mục và bộ kiểm thử. Khi cần chạy, dùng lệnh theo nền tảng trong README.

## Nơi tra cứu

- [README.md](README.md) ghi lệnh chạy nhanh. [docs/setup.md](docs/setup.md) hướng dẫn macOS, Windows, model và xử lý lỗi.
- [docs/project.md](docs/project.md) giữ phạm vi, cột mốc và câu hỏi mở.
- [docs/architecture.md](docs/architecture.md) giữ ranh giới module, ý nghĩa thời gian và bằng chứng.
- [docs/specs/](docs/specs/) giữ hành vi dự kiến và tiêu chí nghiệm thu. Đọc spec liên quan đến task.
- [docs/workflow.md](docs/workflow.md) có quy trình giao việc, kiểm chứng và bàn giao cho thay đổi cần nhiều phiên.
- [Sổ tay .claude](.claude/README.md) giữ bản gốc của rules, roles, commands, skills và kế hoạch. Đọc mục liên quan khi task cần dùng.

## Quy tắc dự án

- Trên máy phát triển của chủ dự án, ưu tiên Qwen qua VPS Google Cloud và SSH tunnel theo [hướng dẫn vận hành](docs/setup.md#qwen-trên-vps-của-chủ-dự-án); kiểm tra tunnel đang dùng trước khi hỏi lại cấu hình hoặc khởi động dịch vụ. Không dừng phiên hay VM đang được sử dụng.
- Đọc mã và test liên quan nếu đã có. Giữ diff đúng phạm vi và bảo toàn thay đổi đang làm của người khác.
- Kết quả khớp nhiều thuộc tính phải có bằng chứng các thuộc tính cùng xuất hiện. Không suy ra đồng thời từ hai quan sát rời nhau trên một track.
- Phân biệt `unknown` do thiếu bằng chứng với `false` khi có bằng chứng phủ định. Track ID chỉ định một track trong phạm vi nguồn/lần xử lý của nó.
- Giữ footage thật, dữ liệu cá nhân, model weights, token và output lớn ngoài Git. Dùng fixture nhỏ, giả lập hoặc có quyền sử dụng rõ ràng. Mặc định dùng dữ liệu giả lập khi thử pipeline.
- Khi đổi hành vi quan sát được, cập nhật spec liên quan và chạy kiểm tra theo acceptance ID. Khi đổi hợp đồng giữa module, cập nhật tài liệu kiến trúc và ghi lại trade-off nếu quyết định có ảnh hưởng lâu dài.
- Với thay đổi tài liệu, kiểm tra link nội bộ bị tác động và whitespace. Khi có test runner, dùng lệnh từ README hoặc manifest và ghi rõ kết quả thực tế. Nêu phần chưa kiểm chứng khi bàn giao.
- Khi người dùng sửa một giả định ảnh hưởng kết quả hoặc khi QA phát hiện lỗi có thể lặp lại, áp dụng [quy trình cập nhật từ lỗi](docs/workflow.md#cập-nhật-từ-lỗi-đã-xác-minh) trước khi bàn giao. Khi sửa một luồng đã có hồi quy, đọc test và hướng dẫn liên quan để dùng lại bài học.
- Khi đổi skill, command, rule hoặc role, sửa bản gốc trong `.claude/`, chạy `python3 -I scripts/sync-ai-config.py` và kiểm tra lại với `--check`.
