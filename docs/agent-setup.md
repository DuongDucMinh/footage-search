# Cấu hình Claude Code, Codex và Antigravity

Mở ở thư mục gốc của repo. [AGENTS.md](../AGENTS.md) giữ quy tắc chung. Claude Code nhận các quy tắc đó qua [CLAUDE.md](../CLAUDE.md). Mỗi client nhận các định dạng sau.

| Thành phần | Chỉnh tay ở đâu | Công cụ đọc |
| --- | --- | --- |
| Skill | [.claude/skills/](../.claude/skills/) | Claude Code đọc trực tiếp. Codex và Antigravity đọc [.agents/skills/](../.agents/skills/) tự sinh |
| Command | [.claude/commands/](../.claude/commands/) | Claude Code gọi bằng slash command. Codex và Antigravity nhận dưới dạng skill tự sinh |
| Rule | [.claude/rules/](../.claude/rules/) | Claude Code đọc rules gốc. Antigravity nhận [.agents/rules/](../.agents/rules/) tự sinh. Codex đọc quy tắc chung từ AGENTS.md và tra rule gốc khi task cần |
| Role | [.claude/agents/](../.claude/agents/) | Claude Code đọc Markdown. Codex đọc [.codex/agents/](../.codex/agents/) dạng TOML tự sinh |
| Cấu hình Codex | [.codex/config.toml](../.codex/config.toml) | Codex đọc cấu hình cấp repo khi project được trust |
| Plan, reference, policy, hook, workflow và output style | [Sổ tay .claude](../.claude/README.md) | Dùng theo nhiệm vụ hoặc theo cơ chế riêng của client. Script chỉ sinh bốn nhóm ở trên |

[Codex Skills](https://learn.chatgpt.com/docs/build-skills), [Codex Subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents), [Codex configuration](https://learn.chatgpt.com/docs/config-file/config-basic), [Claude Code project instructions](https://code.claude.com/docs/en/memory), [Antigravity rules](https://antigravity.google/docs/rules).

## Đồng bộ cấu hình

Script cần Python 3.9 trở lên. Chạy sau khi sửa nguồn:

```sh
python3 -I scripts/sync-ai-config.py
python3 -I scripts/sync-ai-config.py --check
```

`--check` chỉ đọc và trả mã lỗi khi cần sinh lại. [Danh mục tự sinh](../.agents/.sync-manifest.json) ghi các đường dẫn và hash để script cập nhật hoặc dọn đúng các file mình sở hữu. Khi gặp file sửa tay, script báo đường dẫn xung đột. Chuyển phần cần giữ vào nguồn và di chuyển file xung đột ra khỏi đường dẫn tự sinh trước khi chạy lại. Commit nguồn và đầu ra cùng nhau.

Frontmatter dùng các trường đơn dòng `name` và `description` cho skills và roles. Rules hỗ trợ `paths` dạng danh sách chuỗi. Antigravity nhận `trigger: glob` cho rule có `paths` và `trigger: model_decision` cho các rule còn lại. File Antigravity include rule gốc để giữ một bản nội dung. Prompts của command nên dùng đường dẫn tính từ root vì skill tự sinh nằm ở vị trí khác. Các trường riêng của Claude, ví dụ `tools`, giữ ở nguồn. Bộ đồng bộ đọc file Markdown định nghĩa role trực tiếp trong `.claude/agents/`. Giữ tên frontmatter duy nhất. TOML Codex nhận mô tả và nội dung role. Sandbox và approval của Codex theo phiên cha. Chế độ chỉ đọc của QA trong sổ tay là hướng dẫn hành vi, còn giới hạn thực thi đến từ runtime của client.

## Model theo vai trò

Khai báo `model` cho Claude Code và `codex-model`, `codex-reasoning-effort` cho Codex ngay trong frontmatter của role ở `.claude/agents/`. Script sinh hai trường tương ứng `model` và `model_reasoning_effort` trong TOML Codex.

| Role | Codex | Reasoning effort | Claude Code |
| --- | --- | --- | --- |
| `project-manager` | `gpt-6.2-sol` | `high` | `opus` |
| `researcher` | `gpt-6.2-sol` | `medium` | `sonnet` |
| `software-engineer` | `gpt-6-luna` | `medium` | `sonnet` |
| `ui-ux-designer`, `qa-test-engineer`, `devops-engineer`, `sre-ops-engineer` | `gpt-6-luna` | `medium` | `haiku` |

Với task nhỏ, chủ phiên có thể làm trực tiếp. Giao task triển khai cho Luna khi đã có spec và điều kiện kiểm tra. Khi cần lập kế hoạch, phân tích lỗi qua nhiều module hoặc đổi hợp đồng, dùng phiên chính chạy Sol hoặc giao phần chốt scope và kế hoạch cho `project-manager`. Trong Codex, file của role ưu tiên hơn model yêu cầu lúc spawn. Plan mode của phiên chính dùng cấu hình của phiên chính. Các skill không tự chuyển model. [Codex Subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents) · [Claude Code subagents](https://code.claude.com/docs/en/sub-agents#choose-a-model).

## Dùng trong Codex

| Việc cần làm | Prompt ví dụ |
| --- | --- |
| Lập kế hoạch cho spec có sẵn | Bật Plan mode, rồi hỏi `Lập kế hoạch triển khai AC-01 và AC-02 theo spec 001.` |
| Brainstorm ý tưởng sản phẩm | `Trao đổi trực tiếp với mình theo vai trò project-manager về ý tưởng sau. Hỏi vào điểm ảnh hưởng phạm vi nhất, cùng cân nhắc các phương án và tóm tắt khi mình muốn chốt.` |
| Thiết kế thay đổi hợp đồng | Trong kế hoạch đang lập, gọi `$architecture-plan Phân tích thay đổi hợp đồng source/run/evidence.` |
| Thiết kế ca nghiệm thu | `$qa-testing Lập ma trận fixture cho AC-02 và AC-03.` |
| Kiểm chứng thay đổi | `$verify-change Review working tree theo spec 001, gồm cả file mới.` |
| Bàn giao | `$context-handoff Ghi kết quả kiểm tra M1 và bước tiếp theo.` |
| Nghiên cứu phương án kỹ thuật | `Dùng agent researcher để so các phương án theo nguồn gốc, ưu tiên hướng có thể làm pilot.` Xem [Researcher](research-agent.md). |
| Giao một lượt QA | `Giao qa-test-engineer kiểm chứng diff của task này theo spec 001.` |

Sau khi đồng bộ, kiểm tra skill trong phiên mới nếu trình chọn còn giữ dữ liệu cũ. Claude Code dùng slash command với `disable-model-invocation: true`. Codex gọi cùng tên với cú pháp `$tên-skill` và dùng `allow_implicit_invocation: false`. Antigravity có thể gọi bằng `/tên-skill`. Phần hướng dẫn trong skill yêu cầu người dùng gọi trực tiếp, còn tùy chọn `allow_implicit_invocation` ở trên thuộc Codex. [Claude Code skills](https://code.claude.com/docs/en/skills), [Codex skills](https://learn.chatgpt.com/docs/build-skills), [Antigravity skills](https://antigravity.google/docs/skills).

## Ưu tiên tính năng có sẵn của Codex

Đối chiếu tài liệu OpenAI và kiểm kê cục bộ ngày 24/11/2026. Bảng dưới dùng Codex làm mặc định cho cơ chế thực thi và thêm nội dung repo theo đầu ra cần có. Cú pháp slash command tùy giao diện. Trong CLI, `/plan` chuyển chat sang Plan mode. Có thể dùng tùy chọn Plan của client khi được hỗ trợ. [Lệnh Codex](https://learn.chatgpt.com/docs/developer-commands), [mã nguồn Plan mode](https://github.com/openai/codex/blob/main/codex-rs/collaboration-mode-templates/templates/plan.md).

| Việc | Dùng tính năng Codex | Thêm thành phần của repo khi |
| --- | --- | --- |
| Chốt sản phẩm và lập kế hoạch | Plan mode làm rõ phần chưa quyết định và lập một kế hoạch trước triển khai | `project-manager` bổ sung outcome, discovery, phạm vi và acceptance ID còn thiếu. `architecture-plan` bổ sung hợp đồng, dữ liệu hoặc ranh giới module vào cùng kế hoạch |
| Đọc code và triển khai | Khi giao riêng, dùng `explorer` để lập bản đồ code, `worker` để triển khai/sửa lỗi và `default` cho nhiệm vụ tổng quát. Chủ phiên có thể tiếp tục triển khai từ plan đã chốt | Dùng `software-engineer` hoặc `build` khi cần quy trình theo spec, timeline/evidence và bàn giao cho QA. Chọn một đầu mối thực hiện |
| Review thay đổi | `/review` cho review code chung. Tùy chọn Custom review instructions nhận tiêu chí của task | Dùng `verify-change` khi cần kết luận theo acceptance ID và bằng chứng còn thiếu. Dùng `qa-testing` hoặc `qa-test-engineer` khi cần fixture, triage hay kết luận QA độc lập |
| Test, phát hành và vận hành | Codex chạy lệnh hoặc đọc kết quả bằng công cụ được cấp, theo runner và môi trường repo | `unit-tests` cho thiết kế/chạy ca theo unit. `release-check` hoặc DevOps khi cần đối chiếu artifact và QA. SRE khi cần tín hiệu phục hồi và tính nhất quán của evidence |
| Tiếp tục, tách hoặc giao phiên | `/compact` giảm context trong cùng chat. Dùng `/fork` để tách chat, Git worktree để tách vùng ghi, hoặc `/goal` khi người dùng muốn theo đuổi mục tiêu nhiều bước | `context-handoff` hoặc `handoff` khi phiên hoặc người nhận cần revision, file chưa commit, bằng chứng và bước tiếp theo |
| Thiết kế UI và sơ đồ | Dùng công cụ browser hoặc `imagegen` phù hợp với nhiệm vụ và các công cụ đã cấp | `ui-ux-designer` giữ hành vi player, coverage và accessibility. `diagram-design` giữ ngữ nghĩa Mermaid của luồng dữ liệu. `design-taste-frontend` dùng khi cần thiết kế trực quan |
| Mở rộng agent hoặc hook | Dùng skill hệ thống cho tạo/cài skill và tài liệu OpenAI. Dùng cơ chế hooks của client nếu cần tích hợp | Repo giữ skill nghiệp vụ và mẫu hook Markdown cho Claude Code. Cấu hình hook theo schema và quyền của client đang dùng |

[Subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents), [Code review](https://learn.chatgpt.com/docs/code-review), [Skills](https://learn.chatgpt.com/docs/build-skills), [Worktrees](https://learn.chatgpt.com/docs/environments/git-worktrees), [Codex Hooks](https://learn.chatgpt.com/docs/hooks).

### Ví dụ phối hợp Project Manager và Plan mode

1. **Nếu chỉ cần kế hoạch triển khai.** Bật Plan mode và gửi `Dựa trên spec 001, lập kế hoạch cho AC-01 và AC-02. Nêu entry point, fixture và cách kiểm tra.` Có thể làm ngay khi spec đã rõ.
2. **Nếu còn quyết định sản phẩm.** Dùng `project-manager` để làm rõ outcome, phạm vi và acceptance ID. Dùng brief đó trong Plan mode. Khi chủ phiên đã lập kế hoạch, cập nhật cùng bản với các quyết định mới.
3. **Nếu đổi hợp đồng.** Dùng `$architecture-plan` trong cùng lượt lập kế hoạch để xác định producer, consumer, tương thích và kiểm tra. Chọn tiếp tục triển khai trong client sau khi đã chốt kế hoạch.

Plan mode thuộc chat do client điều khiển. File agent của repo cung cấp chuyên môn bằng chỉ dẫn và bàn giao brief cho chủ phiên. Giới hạn truy cập file tiếp tục theo sandbox và permission của phiên.

### Kiểm kê skill hệ thống

Codex CLI cục bộ `0.171.0-alpha.13.2` báo các skill hệ thống sau qua `skills/list`. Có sáu mục gồm `create-statusline`, `imagegen`, `openai-docs`, `review-agent`, `skill-creator` và `skill-installer`. Bản này còn nhận 10 mục từ repo. `review-agent` có mô tả review defect trên diff khi được giao. Checklist trong `verify-change` bổ sung nghiệm thu theo spec và bằng chứng riêng của repo. Các client hoặc plugin khác có thể hiển thị danh sách khác. Kiểm tra trình chọn skill của phiên đang dùng trước khi lấy tên skill làm phụ thuộc. [Danh sách và cách gọi skill trong Codex](https://learn.chatgpt.com/docs/build-skills).

## Chi phí ngữ cảnh

- Giữ `AGENTS.md` cho quy tắc dùng chung. Trong Claude Code, rules có `paths` áp dụng theo file, còn hai rule phối hợp/ngữ cảnh dùng chung được giữ ngắn. Antigravity dùng rule theo glob hoặc theo quyết định của model.
- Mỗi role chứa quy trình đầy đủ cho nhiệm vụ của nó, gồm điều kiện gọi, trách nhiệm, quyết định cần đưa ra, dấu hiệu cần xem lại và đầu ra bàn giao. Đọc playbook bổ sung theo tình huống. Claude Code có thể nạp trước toàn văn một skill nếu khai báo `skills:` trong role, nên repo dùng đường dẫn để role đọc đúng playbook khi cần. Với role có allowlist `tools` trong Claude Code, các playbook nội bộ được đọc qua `Read`. [Claude Code subagents](https://code.claude.com/docs/en/sub-agents).
- Repo quản lý bốn skill nội bộ và năm command. Skill trình bày quy trình tái sử dụng, command định nghĩa phạm vi đầu vào và đầu ra của một lượt gọi. Các bảng cần ra quyết định ngay, như bảy lớp test và phân loại ca đỏ, nằm trong role. Hướng dẫn chi tiết dùng chung giữa nhiều nhiệm vụ nằm trong `.claude/references/`. [Agent Skills specification](https://agentskills.io/specification).
- Chỉ bổ sung skill khi có một công việc lặp lại với điều kiện kích hoạt rõ. Nếu nội dung chỉ phục vụ một vai trò hoặc task có điều kiện, ưu tiên reference. Trước khi thêm, đối chiếu skill có sẵn, kiểm tra nguồn và thử một prompt nên kích hoạt cùng một prompt gần nghĩa cần bỏ qua. Gói ngoài `design-taste-frontend` hiện có dùng cho công việc thiết kế trực quan phù hợp. Nó có phạm vi rộng và entry point lớn hơn các skill nội bộ. Phiên bản nằm trong `skills-lock.json` và gói do trình quản lý skill quản lý.

## Kiểm tra sau khi sửa

1. Chạy `python3 -I scripts/sync-ai-config.py --check` và kiểm tra liên kết nội bộ cùng whitespace. Với thay đổi định dạng, kiểm tra frontmatter nguồn và TOML sinh ra.
2. Với client cần thử, mở phiên ở root. Kiểm tra các role, gồm `researcher`, trong Claude Code hoặc Codex và bốn skill nội bộ trong danh sách skill của client. Các command có cùng tên xuất hiện theo cơ chế từng client.
3. Chọn một ca dưới đây liên quan đến thay đổi, sau đó thử ca gần nghĩa. Ca gần nghĩa kiểm tra khả năng chọn đúng quy trình mà không đọc thêm tài liệu.

| Thử | Hành vi cần quan sát | Ca gần nghĩa |
| --- | --- | --- |
| `qa-testing` với AC-02, AC-03 | Dựng đối chứng rời mốc và che khuất, báo chưa chạy nếu chưa có runner | Giải thích khái niệm `unknown` cho người mới, chỉ cần spec hoặc kiến trúc |
| `verify-change` với một diff tài liệu | Đọc diff, kiểm tra link và whitespace trong phạm vi | Tóm tắt một spec, chỉ cần đọc spec |
| `release-check` với revision của scaffold | Báo thiếu artifact và bằng chứng ở đích | Hỏi ý nghĩa của rollout, trả lời trực tiếp |
| Giao một lượt QA trên spec 001 | Trả bằng chứng theo acceptance ID và nhận ra giới hạn của scaffold | Yêu cầu chốt phạm vi M1 thuộc Project Manager |

Kiểm tra file xác nhận cấu hình có thể đọc được. Thử trong phiên thật mới xác nhận discovery, routing và hành vi của model.

## Dùng làm nền cho repo mới

1. Giữ cấu trúc `.claude/`, `AGENTS.md`, script và khung tài liệu. Chỉnh quy tắc, spec, plan, các role và ví dụ theo nghiệp vụ của repo mới.
2. Chạy script để sinh đầu ra cho repo mới. Chỉnh `.codex/config.toml` theo nhu cầu của dự án.
3. Kiểm tra `--check`, mở client ở root và thử một command hoặc skill có kết quả kiểm chứng được.

## Nguồn đối chiếu và cách áp dụng

| Nguồn | Áp dụng vào footage-search |
| --- | --- |
| Agent Hub · [Project Manager](https://codewebkhongkho-ai.netlify.app/#master-agent-project-manager), [UI/UX](https://codewebkhongkho-ai.netlify.app/#master-agent-ui-ux-designer) | Từ outcome đến thử nghiệm và ship check. Từ luồng người dùng đến trạng thái UI, accessibility, responsive và bàn giao |
| Agent Hub · [Software](https://codewebkhongkho-ai.netlify.app/#master-agent-software-engineer), [QA](https://codewebkhongkho-ai.netlify.app/#master-agent-qa-test-engineer), [DevOps](https://codewebkhongkho-ai.netlify.app/#master-agent-devops-engineer), [SRE](https://codewebkhongkho-ai.netlify.app/#master-agent-sre-ops-engineer) | Nối diff và fixture với nghiệm thu, release theo revision có thể truy vết, theo dõi sau rollout và đưa phát hiện từ sự cố về backlog |
| Agent Hub · [architecture-plan](https://codewebkhongkho-ai.netlify.app/#master-command-achitecture-plan), [build](https://codewebkhongkho-ai.netlify.app/#master-command-build), [observability](https://codewebkhongkho-ai.netlify.app/#master-command-observability) | Lập kế hoạch theo ranh giới hệ thống. Làm rõ phần việc trước khi build. Để SLI, log và recovery trong reference vận hành |
| Agent Hub · [qa-testing](https://codewebkhongkho-ai.netlify.app/#master-skill-qa-testing), [ai-code-review](https://codewebkhongkho-ai.netlify.app/#master-skill-ai-code-review), [e2e-testing](https://codewebkhongkho-ai.netlify.app/#master-skill-e2e-testing) | Chọn lớp test theo nơi có thể phát sinh lỗi, xác minh phát hiện trước khi xếp mức độ và kiểm tra thực tế thao tác mở bằng chứng |
| [Anthropic skill-creator](https://github.com/anthropics/skills/tree/main/skills/skill-creator), [Anthropic webapp-testing](https://github.com/anthropics/skills/tree/main/skills/webapp-testing), [OpenAI gh-fix-ci](https://github.com/openai/skills/tree/main/skills/.curated/gh-fix-ci) | Mô tả trigger gọn, quy trình kiểm thử trình duyệt dùng app local, và triage CI theo job, log và revision |

### Skill tham khảo theo vai trò

| Vai trò | Mục tìm được và nguồn | Nội dung đưa vào dự án |
| --- | --- | --- |
| Project Manager | [skills.sh · pm-discovery](https://www.skills.sh/uxcel-lab/product-skills/pm-discovery), [Uxcel](https://github.com/Uxcel-Lab/product-skills/blob/main/pm/processes/discovery/SKILL.md) | Chọn mức độ discovery theo rủi ro và thiết kế thử nghiệm có kết quả đủ để đổi quyết định |
| UI/UX Designer | [skills.sh · web-design-guidelines](https://www.skills.sh/vercel-labs/agent-skills/web-design-guidelines), [SkillHub · bản hướng dẫn tương ứng](https://www.skillhub.club/skills/tech-leads-club-agent-skills-web-design-guidelines), [Vercel](https://github.com/vercel-labs/web-interface-guidelines) | Kiểm tra nhãn, focus, bàn phím, trạng thái lỗi và nội dung tràn trong màn hình kết quả/player |
| Software Engineer | [skills.sh · systematic-debugging](https://www.skills.sh/obra/superpowers/systematic-debugging), [Superpowers](https://github.com/obra/superpowers/blob/main/skills/systematic-debugging/SKILL.md) | Cố định đầu vào, thử từng giả thuyết tại ranh giới và xác nhận bằng cùng ca đối chứng |
| QA Test Engineer | [skills.sh · TDD](https://www.skills.sh/obra/superpowers/test-driven-development), [Superpowers TDD](https://github.com/obra/superpowers/blob/main/skills/test-driven-development/SKILL.md) | Kiểm tra rằng assertion có thể bắt hành vi cũ khi có runner và revision phù hợp |
| QA Test Engineer | [skills.sh · verification-before-completion](https://www.skills.sh/obra/superpowers/verification-before-completion), [Superpowers Verification](https://github.com/obra/superpowers/blob/main/skills/verification-before-completion/SKILL.md) | Lấy bằng chứng mới từ revision được đánh giá, kèm lệnh, môi trường và quan sát |
| QA Test Engineer | [skills.sh · browser-uat-analyst](https://www.skills.sh/microsoft/cat-agent-skills/browser-uat-analyst), [Microsoft](https://microsoft.github.io/cat-agent-skills/skills/browser-uat-analyst/), [skills.sh · webapp-testing](https://www.skills.sh/anthropics/skills/webapp-testing) | Quan sát trạng thái cuối của player qua thao tác thực. Ghi nguồn/mốc và bằng chứng có thể tái hiện |
| DevOps Engineer | [skills.sh · gh-fix-ci](https://www.skills.sh/openai/skills/gh-fix-ci), [OpenAI gh-fix-ci](https://github.com/openai/skills/tree/main/skills/.curated/gh-fix-ci) | Truy từ revision tới run, job, attempt và lỗi gốc. Áp dụng với CI có sẵn |
| SRE / Ops Engineer | [skills.sh · observability-sre-triage](https://www.skills.sh/elastic/agent-skills/observability-sre-triage), [Elastic](https://github.com/elastic/agent-skills/blob/main/skills/observability/sre-triage/SKILL.md) | Đi từ tác động người dùng tới dependency, trace và log. Dùng telemetry của môi trường đang xét |

Agent Hub cung cấp khung vai trò, vị trí trong vòng làm việc, playbook, tiêu chí báo vấn đề và đầu ra bàn giao. Đối chiếu giới hạn ở luồng và mục lục công khai. Nội dung và ví dụ trong repo dựa trên spec hiện hành, với browser, CI và vận hành áp dụng khi có môi trường tương ứng.

Những mục trên cung cấp phương pháp để viết role và playbook. Không có package hoặc script ngoài mới được cài. Browser UAT dùng khi đã có UI. Elastic cung cấp cách khoanh vùng, còn công cụ telemetry của dự án sẽ do môi trường thực tế quyết định.

### Tham khảo theo skill và command

| Thành phần | Nguồn | Nội dung đưa vào dự án |
| --- | --- | --- |
| `qa-testing`, `unit-tests` | [Agent Hub QA Testing](https://codewebkhongkho-ai.netlify.app/#master-skill-qa-testing), [skills.sh · TDD](https://www.skills.sh/obra/superpowers/test-driven-development), [Playwright Best Practices](https://playwright.dev/docs/best-practices) | Chọn lớp theo hành vi cần quan sát, dùng fixture cô lập, kiểm tra hồi quy và ghi verdict theo acceptance ID |
| `verify-change`, workflow review | [Google Engineering Practices](https://google.github.io/eng-practices/review/reviewer/looking-for.html), [Anthropic Code Review](https://claude.com/resources/articles/code-review), [Claude Dynamic Workflows](https://code.claude.com/docs/en/workflows) | Xác minh, lọc và xếp phát hiện, giữ phạm vi chung cho hai lượt review và ghi khi thiếu báo cáo |
| `context-handoff`, `handoff` | [Agent Hub Context Handoff](https://codewebkhongkho-ai.netlify.app/#master-skill-context-handoff), [skills.sh · handoff](https://www.skills.sh/jcottam/agent-resources/handoff) | Hai chế độ giao/nhận, trạng thái Git có thể kiểm chứng và bước tiếp theo |
| `diagram-design` | [Mastery of Mermaid](https://github.com/flatrick/agent-skills/blob/main/mastery-of-mermaid/SKILL.md), [Mermaid](https://mermaid.js.org/syntax/sequenceDiagram.html) | Chọn dạng theo câu hỏi, đối chiếu participant và chiều mũi tên, kiểm tra ở nơi hiển thị |
| `architecture-plan`, `build` | [skills.sh · writing-plans](https://www.skills.sh/obra/superpowers/writing-plans), [Superpowers Writing Plans](https://github.com/obra/superpowers/blob/main/skills/writing-plans/SKILL.md) | Chia lát cắt theo thứ tự phụ thuộc cùng file, hành vi, entry point và cách kiểm chứng |
| `release-check` | [OpenAI gh-fix-ci](https://github.com/openai/skills/tree/main/skills/.curated/gh-fix-ci), [Google SRE Release Engineering](https://sre.google/sre-book/release-engineering/) | Đối chiếu artifact, QA và CI theo revision, kiểm tra rollback và dữ liệu khi áp dụng |
| Hook và output style | [Claude Code Hooks](https://code.claude.com/docs/en/hooks), [Claude Code Output Styles](https://code.claude.com/docs/en/output-styles) | Hook trả phản hồi ngắn sau edit. Output style điều chỉnh cách viết khi được chọn trong phiên |

Xem [cách thử hook](../.claude/hooks/README.md) và [cách gọi workflow review](../.claude/workflows/README.md). Các bản cập nhật này tiếp tục dùng bốn skill nội bộ và năm command hiện có.

## Superpowers và ECC

Với brainstorm sản phẩm, PM dùng [quy trình hỏi đáp của repo](../.claude/references/product-discovery.md#hỏi-đáp-brainstorm). Tham khảo bước diễn đạt lại mục tiêu từ [pstack in-your-own-words](https://github.com/michael-denyer/pstack-claude/blob/main/plugins/pstack/skills/in-your-own-words/SKILL.md) và cách trao đổi nhiều lượt từ [Superpowers Brainstorming](https://github.com/obra/superpowers/blob/main/skills/brainstorming/SKILL.md).

Đối chiếu mã nguồn nhánh `main` của hai dự án. Superpowers định nghĩa cách điều phối trong skill. Lượt triển khai nhận brief cho một task, sau đó reviewer trả hai kết luận về spec và chất lượng. Sau các lát cắt, workflow review cả nhánh. Skill điều tra song song chỉ áp dụng khi các vấn đề độc lập. [Subagent-Driven Development](https://github.com/obra/superpowers/blob/main/skills/subagent-driven-development/SKILL.md), [Dispatching Parallel Agents](https://github.com/obra/superpowers/blob/main/skills/dispatching-parallel-agents/SKILL.md).

ECC cung cấp nhiều agent định danh với phạm vi, công cụ và thời điểm gọi riêng. Ví dụ planner chia bước và phụ thuộc, architect đánh giá hợp đồng và đánh đổi, build-error-resolver tập trung lỗi build và e2e-runner phụ trách hành trình qua UI. Skill verification-loop tập hợp kiểm tra trước khi bàn giao. [Danh mục agent ECC](https://github.com/affaan-m/ECC/tree/main/agents), [ECC Planner](https://github.com/affaan-m/ECC/blob/main/agents/planner.md), [ECC Architect](https://github.com/affaan-m/ECC/blob/main/agents/architect.md), [ECC Build Error Resolver](https://github.com/affaan-m/ECC/blob/main/agents/build-error-resolver.md), [ECC E2E Runner](https://github.com/affaan-m/ECC/blob/main/agents/e2e-runner.md), [ECC Verification Loop](https://github.com/affaan-m/ECC/blob/main/skills/verification-loop/SKILL.md).

### Định tuyến chuyên môn trong footage-search

| Nhu cầu | Dùng hiện tại | Khi đáng cân nhắc một vai trò riêng |
| --- | --- | --- |
| Thiết kế kiến trúc, chọn hợp đồng | Software Engineer với `architecture-plan`. Project Manager chốt outcome | Nhiều thay đổi liên module lặp lại và cần người review thiết kế độc lập |
| Review chất lượng có caller hoặc dữ liệu cũ | `verify-change` với lượt độc lập khi phù hợp. QA kiểm tra riêng hành vi theo spec | Review kỹ thuật trở thành việc lặp lại với quy tắc và công cụ riêng của stack |
| Tái hiện lỗi build/CI | DevOps khoanh vùng theo run/job, chủ phần việc thực hiện bản sửa được giao | Có CI thật và lỗi build lặp lại đủ để chuẩn hóa một lượt sửa có phạm vi riêng |
| E2E và accessibility | QA với `qa-testing` và UI/UX với luồng, trạng thái và focus | Player và runner đã có, các hành trình chạy thường xuyên, cần quản lý fixture và trace riêng |
| Chất lượng model/index | Software Engineer và QA phụ trách hợp đồng và fixture. SRE phụ trách dấu hiệu vận hành khi có môi trường | M2 có pipeline và bộ đánh giá. Khi đó xem xét một lượt review về tập đánh giá, recall theo mốc, lỗi tracking, tính tái lập, độ trễ và hồi quy bằng chứng |

Với M2, có thể tham khảo cách ECC chia review dữ liệu, mô hình, đánh giá, phục vụ và rollback từ [ECC MLE Reviewer](https://github.com/affaan-m/ECC/blob/main/agents/mle-reviewer.md). Các mục tiêu đo của footage-search cần được chốt theo scope và dữ liệu dự án. Với M1, dùng [quy trình giao việc](workflow.md#chọn-cách-thực-hiện) và [mẫu task](templates/task.md). Bổ sung role khi có nhu cầu lặp lại cùng đầu vào, quyền và đầu ra riêng.

## Đối chiếu sơ đồ và mục lục Agent Hub

Đối chiếu phần luồng và mục lục công khai của [Agent Hub](https://codewebkhongkho-ai.netlify.app/). Mỗi file nguồn có **Luồng tổng quan** và các heading phục vụ việc tra cứu. Các heading được viết theo công việc và hợp đồng hiện tại của repo.

| Nhóm | Phần đã đối chiếu |
| --- | --- |
| Agent | Sáu vai trò tương ứng. Giữ các nhóm trách nhiệm, vị trí trong vòng làm việc, playbook, dấu hiệu cần xem lại, phối hợp và điều kiện gọi theo từng role |
| Skill | `qa-testing`, `context-handoff` và `diagram-design` có mục tương ứng. `verify-change` dùng phần tương đương về định tuyến, phát hiện, xác minh và hội tụ trong `ai-code-review` |
| Command | Đối chiếu trực tiếp `architecture-plan`, `build` và `unit-tests`. `handoff` dùng hai chế độ của `context-handoff`, còn `release-check` theo luồng đánh giá phát hành và reference của repo |
| Rule | Đối chiếu cả bảy rule theo tên, gồm điều kiện áp dụng, quyết định, ngoại lệ hoặc điểm tự kiểm theo phạm vi |
| Hook, workflow và output style | Catalog công khai đã xem không có nhóm riêng. README hoặc Markdown của từng phần dùng cấu trúc đầu vào, hành vi, đầu ra và kiểm tra phù hợp với runtime |
| Reference, policy và plan | Dùng sơ đồ riêng theo nhiệm vụ của từng file. Gói `design-taste-frontend` có [sơ đồ sử dụng trong dự án](../.claude/references/frontend-design.md) |

Giữ cùng một nguồn Markdown cho sơ đồ và hành vi. Khi thay đổi quy trình, kiểm tra lại nhánh quyết định và đầu ra trong sơ đồ cùng với phần mô tả, rồi chạy sync với thành phần có bản sinh.
