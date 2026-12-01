# ADR 0001 · Một nguồn cấu hình cho các coding agent

Trạng thái **áp dụng cho scaffold** · 2026-11-22

## Bối cảnh

Footage Search dùng Codex trước và cần tái sử dụng cùng quy trình cho Claude Code và Antigravity. Mỗi client phát hiện cấu hình qua đường dẫn và định dạng riêng.

## Quyết định

- Giữ quy tắc chung trong `AGENTS.md`. `CLAUDE.md` import file này cho Claude Code.
- Chỉnh tay skills, commands, rules, roles và tài liệu tra cứu trong `.claude/`. Script sinh skill và rule trong `.agents/` cùng role TOML trong `.codex/agents/`. Giữ cấu hình dự án viết tay trong `.codex/config.toml`.
- Commit đầu ra cùng nguồn. Dùng `--check` để phát hiện lệch. Chỉ dọn file có trong danh mục tự sinh và còn khớp nội dung đã ghi nhận.
- Giữ kế hoạch và tài liệu tham khảo ở sổ tay. Giữ phạm vi, kiến trúc, spec và cách bàn giao chung trong `docs/`. [Hướng dẫn cấu hình](../agent-setup.md).

## Hệ quả

Có thể thấy hai thư mục skill trong checkout. Mỗi skill chỉ có một nơi chỉnh tay. Bản sao ở đường dẫn discovery cho phép Codex và Antigravity đọc trực tiếp. Hành vi dành riêng cho từng client như hook hay workflow có thể yêu cầu tích hợp riêng.
