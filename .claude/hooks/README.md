# Hook cảnh báo whitespace Markdown

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Hook cảnh báo whitespace Markdown
    A["PostToolUse sau Write hoặc Edit"] --> B{"Payload có đường dẫn Markdown trong repo?"}
    B -->|Không| C["Không trả cảnh báo"]
    B -->|Có| D["Đọc UTF-8 và dò whitespace cuối dòng"]
    D --> E{"Có dòng bị đánh dấu?"}
    E -->|Không| C
    E -->|Có| F["Trả additionalContext, tối đa 10 dòng"]
```

## Event, matcher và đầu vào

[Cấu hình mẫu](settings.example.json) gắn `PostToolUse` với `Write|Edit` và timeout 5 giây. [Script](check-markdown.py) đọc `tool_input.file_path` từ payload JSON, xác định vị trí theo `CLAUDE_PROJECT_DIR` rồi kiểm tra file Markdown đã sửa trong project. Khi phát hiện, hook trả `additionalContext` với tối đa 10 số dòng. Hai dấu cách có thể là xuống dòng Markdown chủ ý, hãy xem đoạn văn trước khi sửa.

## Đầu ra và trường hợp bỏ qua

Hook phát thông báo khi phát hiện whitespace. Có thể đọc thông báo cùng kết quả edit. Phần file ngoài repo, payload không hợp lệ hoặc mục không đọc được sẽ không phát cảnh báo.

## Kiểm tra trước khi bật

Từ repo root, dùng Python 3.9+ và payload giả lập. Thử một Markdown sạch, một Markdown có whitespace và một đường dẫn ngoài repo. Ca sạch và ngoài repo không in phản hồi.

```sh
printf '%s\n' '{"tool_input":{"file_path":"README.md"}}' |
  CLAUDE_PROJECT_DIR="$PWD" python3 -I .claude/hooks/check-markdown.py
```

Payload thiếu hoặc sai kiểu, file không đọc được và symlink trỏ ngoài repo được bỏ qua. Script chỉ đọc file và trả phản hồi từ sự kiện, nên vẫn cần kiểm tra diff staged, unstaged và file mới khi nghiệm thu tài liệu.

## Bật trong Claude Code

Ghép mục `hooks` từ mẫu vào `.claude/settings.local.json` hiện có nếu muốn áp dụng tại máy. Giữ các hook khác đang dùng. Xác nhận matcher trong `/hooks` rồi thử một lần sửa Markdown bằng tool được cấu hình. Có thể dùng mẫu để chia sẻ cấu hình project khi nhóm quyết định bật chung.

Hook chỉ quan sát lượt chỉnh qua tool đã đăng ký. Với Bash, trình soạn thảo khác hoặc check toàn repo, dùng `git diff --check`, `git diff --cached --check` và kiểm tra riêng file mới liên quan.

[Claude Code Hooks](https://code.claude.com/docs/en/hooks).
