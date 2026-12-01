# Sổ tay coding agent

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Sổ tay coding agent
    A["Yêu cầu sản phẩm hoặc thay đổi kỹ thuật"] --> B["Chọn role hoặc command"]
    B --> C["Mở skill và phần tra cứu cần dùng"]
    C --> D["Triển khai hoặc kiểm chứng"]
    D --> E["Bàn giao kết quả theo revision"]
```

Sửa cấu hình gốc trong `.claude/`. Claude Code đọc cấu trúc này trực tiếp. Sau khi sửa skill, command, rule hoặc role, chạy lệnh từ root:

```sh
python3 -I scripts/sync-ai-config.py
python3 -I scripts/sync-ai-config.py --check
```

| Bản gốc | Cách dùng và đầu ra |
| --- | --- |
| [skills/](skills/) | Skill Claude Code. Script copy toàn bộ thư mục sang `.agents/skills/` |
| [commands/](commands/) | Slash command Claude Code. Script chuyển thành skill cùng tên cho Codex và Antigravity |
| [rules/](rules/) | Rules Claude Code. Script sinh entry có `trigger` trong `.agents/rules/` cho Antigravity |
| [agents/](agents/) | Các vai trò Claude Code. Script sinh TOML tương ứng trong `.codex/agents/` |
| [plans/](plans/), [references/](references/) | [Kế hoạch M1](plans/m1-appearance-search.md) và [ngữ nghĩa timeline](references/timeline-evidence.md) |
| [policies/](policies/), [hooks/](hooks/) | Hướng dẫn thao tác và hook mẫu cho Markdown |
| [workflows/](workflows/), [output-styles/](output-styles/) | Mẫu review hai lượt và kiểu trình bày bàn giao của Claude Code |

Skill và role nội bộ có bản tự sinh cho từng client. Nội dung chuẩn nằm trong `.claude/`. Commit thay đổi nguồn cùng các tệp tự sinh để người khác mở repo dùng ngay. [Hướng dẫn các client và tái sử dụng](../docs/agent-setup.md).

## Chọn vai trò theo đầu ra

Với task nhỏ, chủ phiên có thể đi thẳng tới bước cần làm. Với thay đổi cần phối hợp, vòng bàn giao thường đi từ mục tiêu qua thiết kế và triển khai tới kiểm chứng, phát hành và vận hành. Phát hiện vận hành có thể trở thành đầu bài tiếp theo.

| Vai trò | Giao khi cần | Đầu ra và nơi tra cứu |
| --- | --- | --- |
| [Project Manager](agents/project-manager.md) | Chốt outcome, phạm vi hoặc thử giả định | Spec, acceptance ID và quyết định còn mở. [Discovery](references/product-discovery.md) |
| [Researcher](agents/researcher.md) | Tìm và đối chiếu nguồn để chọn phương án | Bảng bằng chứng, khuyến nghị và pilot. [Nguồn phương pháp và cách dùng](../docs/research-agent.md) |
| [UI/UX Designer](agents/ui-ux-designer.md) | Thiết kế hoặc review cách dùng kết quả và player | Luồng, bảng trạng thái, dữ liệu API và hành vi focus. [Trạng thái tra soát](references/search-ux.md) |
| [Software Engineer](agents/software-engineer.md) | Triển khai hoặc sửa lỗi theo task | Diff, entry point, fixture và kết quả để QA tái hiện. [Chẩn đoán và hợp đồng](references/implementation.md) |
| [QA Test Engineer](agents/qa-test-engineer.md) | Kiểm chứng độc lập theo spec hoặc diff | Phát hiện và kết luận theo acceptance ID. [Chọn lớp và kết luận QA](references/quality-verification.md) |
| [DevOps Engineer](agents/devops-engineer.md) | Điều tra CI hoặc đánh giá bản build | Bằng chứng tái lập, revision và điều kiện release. [Release readiness](references/release-readiness.md) |
| [SRE / Ops Engineer](agents/sre-ops-engineer.md) | Thiết kế quan sát hoặc kiểm tra khôi phục | Triệu chứng, tín hiệu, phạm vi và bằng chứng phục hồi. [Vận hành](references/reliability-operations.md) |

Role là người chịu trách nhiệm cho một lượt giao việc. Skill cung cấp một quy trình có thể dùng từ nhiều role. Command nhận đầu vào trực tiếp của người dùng. Mở reference khi bước đang làm cần tới chi tiết trong đó. Quy trình phối hợp và bàn giao nằm ở [docs/workflow.md](../docs/workflow.md).

Trong Codex, dùng [bảng chọn tính năng và role](../docs/agent-setup.md#ưu-tiên-tính-năng-có-sẵn-của-codex) để tránh hai lượt làm cùng mục tiêu. Plan mode dùng spec hoặc brief sản phẩm làm đầu vào. `explorer` và `worker` phù hợp với lượt giao việc kỹ thuật chung. Gọi role của repo khi cần quyết định hoặc bằng chứng theo nghiệp vụ.

## Tìm sơ đồ và mục lục

Mở file nguồn trong bảng trên và xem phần **Luồng tổng quan** ngay dưới tiêu đề. Sơ đồ thể hiện đầu vào, quyết định, các nhánh quan trọng và đầu ra. Các heading kế tiếp là mục lục nghiệp vụ của file. Với hook và workflow, xem README bên cạnh script để đọc sơ đồ và cách gọi. Với gói ngoài, xem [luồng dùng design-taste-frontend](references/frontend-design.md).

Dùng bản Markdown nguồn khi cần xem hình. Các skill hoặc command sinh dưới `.agents/skills/` mang theo Mermaid. Rule sinh dưới `.agents/rules/` trỏ tới nguồn, còn TOML role chứa chỉ dẫn dành cho Codex. GitHub hỗ trợ sơ đồ Mermaid trong Markdown. [GitHub Docs](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/creating-diagrams).
