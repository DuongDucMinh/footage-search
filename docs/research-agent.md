# Researcher

Dùng role `researcher` khi cần tìm paper, công bố, benchmark hoặc dự án để ra quyết định kỹ thuật. [File agent](../.claude/agents/researcher.md) chứa workflow, sơ đồ và định dạng đầu ra. Đầu ra đi vào discovery, kế hoạch kỹ thuật hoặc thiết kế pilot.

## Cách giao việc

- **Codex hoặc Claude Code.** Mở repo và yêu cầu `Dùng agent researcher để so các hướng lập chỉ mục theo ngoại hình cho video đã ghi. Ưu tiên nguồn gốc, đọc phương pháp và giao thức đánh giá. Nêu hướng đáng thử trước cùng baseline, dữ liệu và dấu hiệu để đổi quyết định.`
- **Dự án khác.** Sao chép [researcher.md](../.claude/agents/researcher.md) vào `.claude/agents/` của dự án đích. Với Claude Code, file Markdown được nạp theo tên frontmatter. Với Codex, bộ đồng bộ của repo tạo `.codex/agents/researcher.toml`. Nếu dự án đích dùng bộ cấu hình khác, có thể lấy TOML trong [.codex/agents/](../.codex/agents/). Cấp công cụ tìm kiếm và đọc nguồn theo khả năng của client. [Claude Code Subagents](https://code.claude.com/docs/en/sub-agents), [Codex Subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents).
- **Đầu vào hữu ích.** Mô tả quyết định cần chốt, cách hiện tại, giới hạn phần cứng hoặc chi phí, quyền dùng dữ liệu, metric và nguồn đã biết. Những điểm còn mở có thể được ghi thành giả định.

## Trao đổi với Project Manager

1. PM gửi brief gồm quyết định cần chốt, outcome, tiêu chí, ràng buộc và câu hỏi còn mở.
2. Researcher trả bằng chứng, giới hạn và phương án. Nếu một phát hiện có thể đổi phạm vi hoặc thứ tự ưu tiên, Researcher phản hồi sớm để PM có thể trả lời hoặc đem lựa chọn ra trao đổi với người dùng.
3. PM gửi lại quyết định, tiêu chí mới hoặc yêu cầu pilot. Researcher cập nhật phần bị tác động và bàn giao kết quả cuối.

Ở Codex, chủ phiên có thể chuyển brief và phản hồi qua từng lượt giao việc. Ở Claude Code, hai role khai báo `SendMessage` để trao đổi trực tiếp khi agent đã được đặt tên và phiên cung cấp công cụ. Khi thiếu kênh trực tiếp, dùng chủ phiên chuyển tiếp. [Codex Subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents), [Claude Code Subagents](https://code.claude.com/docs/en/sub-agents).

Prompt mẫu. `Cho project-manager và researcher phối hợp để chọn phương án tra soát cho M1. PM chốt outcome, researcher đánh giá bằng chứng. Nếu bằng chứng làm đổi tiêu chí, chuyển câu hỏi về PM rồi cập nhật khuyến nghị.`

## Đối chiếu PaperOrchestra

Đã đọc bản công bố COLM 2026 và mã nguồn tại commit `d9bae997e793a015ed38bb1605be9eb58c00284f`. Pipeline gốc biến ý tưởng, log thực nghiệm, template và quy định hội nghị thành outline, tìm tài liệu, sinh hình tùy chọn, viết bản thảo và tinh chỉnh. [Bài báo COLM 2026](https://proceedings.colm.cc/paper_files/paper/2026/file/6546d4ab1e224ea9625c7c42ad25d6c8-Paper-Conference.pdf), [Pipeline tại revision đã đọc](https://github.com/google-research/paper-orchestra/blob/d9bae997e793a015ed38bb1605be9eb58c00284f/methods/paper_writer_with_plotting.py).

| Bước trong upstream | Áp dụng trong role `researcher` |
| --- | --- |
| Outline lập nhóm phương pháp, hướng tìm nền tảng, tìm nguồn gốc và tìm giới hạn | Chốt câu hỏi quyết định và các hướng tìm có thể đổi khuyến nghị. [Outline prompt](https://github.com/google-research/paper-orchestra/blob/d9bae997e793a015ed38bb1605be9eb58c00284f/methods/prompts/outline_agent.py) |
| Hybrid Literature Agent dùng Google Search để tìm ứng viên, tra Semantic Scholar theo tiêu đề, gộp theo tiêu đề chuẩn hóa và tạo citation bank | Tách phát hiện và xác minh. Mở trang công bố/PDF hoặc repo gốc, giữ trạng thái công bố, định danh, phiên bản và vị trí hỗ trợ mỗi nhận định. [Literature agent](https://github.com/google-research/paper-orchestra/blob/d9bae997e793a015ed38bb1605be9eb58c00284f/methods/agents/literature_review_agent.py), [Tra cứu metadata](https://github.com/google-research/paper-orchestra/blob/d9bae997e793a015ed38bb1605be9eb58c00284f/utils/scholar_utils.py) |
| Prompt tổng hợp theo họ phương pháp, trích dẫn từ citation bank và giới hạn tuyên bố vượt baseline theo log | So protocol trước khi so số. Gắn nguồn sát nhận định và tách kết quả đã công bố, kết quả dự án và suy luận chuyển giao. [Literature prompt](https://github.com/google-research/paper-orchestra/blob/d9bae997e793a015ed38bb1605be9eb58c00284f/methods/prompts/literature_review_agent.py) |
| Pipeline tinh chỉnh bản thảo và dùng evaluator riêng cho chất lượng, phạm vi citation | Tự kiểm các nguồn quyết định, tìm phản chứng và bàn giao benchmark hoặc pilot có dấu hiệu đổi quyết định. [Chấm chất lượng related work](https://github.com/google-research/paper-orchestra/blob/d9bae997e793a015ed38bb1605be9eb58c00284f/autoraters/lit_review_quality.py), [Đánh giá citation](https://github.com/google-research/paper-orchestra/blob/d9bae997e793a015ed38bb1605be9eb58c00284f/autoraters/citation_f1.py) |

Phần literature trong mã upstream nhận abstract đã làm giàu. Đề xuất triển khai cần đọc phương pháp, setup, bảng kết quả hoặc mã gốc ở các nguồn quyết định. Benchmark trong paper đánh giá chất lượng bản thảo AI/ML từ dữ liệu CVPR và ICLR. Khả năng lựa chọn phương án kỹ thuật cho một dự án khác cần được kiểm tra bằng bằng chứng và pilot của chính dự án.

File role dùng chỉ dẫn viết riêng dựa trên phương pháp đã đọc. Pipeline LaTeX, API client, prompt gốc và evaluator upstream không phải phụ thuộc của cấu hình mới.
