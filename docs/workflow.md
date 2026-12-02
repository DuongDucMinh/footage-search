# Quy trình giao việc, kiểm chứng và bàn giao

Mở phiên ở thư mục gốc của repo. Khi giao việc, cung cấp mục tiêu, phạm vi, file hoặc issue khởi điểm và điều kiện để kiểm tra. Với thay đổi nhỏ, một prompt có đủ các điểm đó và kết quả kiểm tra trong phiên là đủ.

## Làm việc từ một checkout mới

1. Làm theo [hướng dẫn cài đặt macOS hoặc Windows](setup.md). Dùng [kho thử](#kiểm-tra-giao-diện-với-kho-thử) để kiểm tra một truy vấn, thứ tự thẻ và thao tác mở video.
2. Đọc [kiến trúc hiện tại](architecture.md) và spec liên quan. Với truy vấn nhiều thuộc tính, kiểm tra bằng chứng cùng mốc, trạng thái chưa xác minh và đúng nguồn media.
3. Lấy bản mới trên `main` và tạo nhánh ngắn theo hạng mục. Ví dụ sau chạy được từ Terminal hoặc PowerShell.

   ```sh
   git switch main
   git pull --ff-only origin main
   git switch -c codex/short-task-name
   ```

4. Chia commit theo mục đích. Dùng [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/), ví dụ `fix(worker): support Windows library locking` hoặc `docs(setup): add Windows and macOS commands`. Với thay đổi hành vi, ghi lý do và cách xác minh trong phần thân commit.
5. Push nhánh và mở pull request để nhóm duyệt. Ghi spec hoặc acceptance ID, lệnh đã chạy, kết quả và môi trường chưa kiểm chứng. Đính kèm ảnh hoặc dashboard khi cần tái hiện.

### Lệnh kiểm chứng

| Mục tiêu | macOS | Windows PowerShell |
| --- | --- | --- |
| Test API, media và hợp đồng tra cứu | `.venv/bin/python -m pytest -q` | `.\.venv\Scripts\python.exe -m pytest -q` |
| Benchmark fixture qua 11 cấu hình | `.venv/bin/python scripts/benchmark-hybrid.py retrieval --fixture --repeat 2` | `.\.venv\Scripts\python.exe scripts\benchmark-hybrid.py retrieval --fixture --repeat 2` |
| Kiểm tra cấu hình agent tự sinh | `.venv/bin/python -I scripts/sync-ai-config.py --check` | `.\.venv\Scripts\python.exe -I scripts\sync-ai-config.py --check` |

[GitHub Actions](../.github/workflows/ci.yml) chạy fixture trên macOS, Windows và Ubuntu. Test dùng media sinh từ FFmpeg và model giả lập. Khi đổi model hoặc pipeline, chạy thêm một clip thật trong kho riêng. Lưu cấu hình, ID nguồn, mốc bằng chứng, thời gian và đầu ra từng lượt. [Cách đo trên dữ liệu thật](benchmark-hybrid.md).

### Kiểm tra giao diện với kho thử

Cài extra `test` trong môi trường của dự án. Kho thử tạo video nền màu và kết quả cố định trong thư mục tạm. Bạn có thể dùng kho này để kiểm tra UI khi Ollama chưa chạy.

```sh
.venv/bin/python -m uvicorn --app-dir tests fixture_server:app --host 127.0.0.1 --port 8766
```

```powershell
.\.venv\Scripts\python.exe -m uvicorn --app-dir tests fixture_server:app --host 127.0.0.1 --port 8766
```

Mở [Tra cứu thử](http://127.0.0.1:8766/#tra-cuu), chọn khu vực `school` và gửi `áo sọc, mũ trắng, túi giấy`. Thẻ đầu là **G639 · first.mp4**, khớp **3/3** tại **00:01.100**. Dùng [app cổng 8765](../README.md#bắt-đầu) để kiểm tra pipeline thật.

## Từ yêu cầu đến bàn giao

| Bước | Đầu ra có thể kiểm tra |
| --- | --- |
| Xác định hành vi | Spec hiện hành hoặc tiêu chí nghiệm thu trong task. Nếu có lựa chọn còn mở ảnh hưởng kết quả, ghi giả định hoặc câu hỏi cần chốt |
| Thiết kế khi cần | Cách chia việc, dữ liệu qua các module, thứ tự thực hiện và cách kiểm thử. Lưu ADR nếu lựa chọn có ảnh hưởng lâu dài |
| Triển khai | Diff nhỏ đủ để kiểm chứng một phần hành vi, giữ cùng phạm vi với task |
| Kiểm tra | Lệnh đã chạy, kết quả và acceptance ID tương ứng. Kiểm tra ca lỗi hoặc biên do thay đổi tác động |
| Bàn giao | Nhánh/commit hoặc diff đang làm, việc đã kiểm chứng, phần còn mở và bước tiếp theo |

Khi có nhiều người hoặc nhiều phiên agent, ghi mỗi phần việc do ai chịu trách nhiệm và hợp đồng dùng chung nằm ở đâu. Nếu làm song song, tránh cho nhiều phiên cùng sửa một working tree hoặc một module có thay đổi chồng lấn. Sau khi ghép, chạy lại các kiểm tra quan trọng trên kết quả đã tích hợp.

## Cập nhật từ lỗi đã xác minh

Khi người dùng sửa một giả định ảnh hưởng phạm vi hoặc kết quả, hoặc khi QA phát hiện lỗi có thể lặp lại, chủ phiên xử lý bài học trước khi bàn giao. Áp dụng quy trình này ở lần làm việc phát hiện lỗi và đọc lại phần liên quan khi sửa cùng luồng.

1. Xác định điều kiện gây lỗi, nguyên nhân đã xác minh và bằng chứng. Dùng fixture, lệnh kiểm tra, acceptance ID hoặc quyết định rõ ràng của người dùng. Nếu chưa xác định được nguyên nhân, ghi phần đã biết và phép kiểm tra tiếp theo vào handoff.
2. Cập nhật nơi sở hữu hành vi trong phạm vi task. Thêm hoặc sửa regression test nếu suite chưa bắt được lỗi. Sửa skill hay checklist nếu agent bỏ sót bước thực hiện. Ghi quy ước đã được xác nhận vào spec hoặc `AGENTS.md` theo phạm vi áp dụng. Nếu bài học chỉ phục vụ task hiện tại hoặc bản sửa nằm ngoài phạm vi, ghi vào handoff của task cùng bước tiếp theo.
3. Kiểm tra thay đổi và ghi vào bàn giao đường dẫn, lệnh hoặc bằng chứng xác minh. Với regression test, xác nhận ca bắt đúng lỗi cũ khi có thể tái hiện và chạy xanh sau khi sửa. Với thay đổi cấu hình agent, chạy sync và `--check` theo [hướng dẫn cấu hình](agent-setup.md#đồng-bộ-cấu-hình).

Ví dụ, nếu kết quả gộp áo đỏ ở giây 10 và balô đen ở giây 30 của cùng track, thêm fixture buộc truy vấn hai thuộc tính chỉ khớp khi có bằng chứng cùng mốc. Dùng dữ liệu giả lập và giữ bí mật, dữ liệu cá nhân, transcript ngoài ghi chú trong repo.

## Chọn cách thực hiện

| Tình huống | Cách làm | Điểm bàn giao |
| --- | --- | --- |
| Một thay đổi nhỏ, rủi ro thấp | Chủ phiên triển khai và kiểm tra qua entry point | Kết quả theo tiêu chí và phần chưa kiểm chứng |
| Một thay đổi có rủi ro về dữ liệu hoặc nhiều caller | Một người triển khai. Tách lượt kiểm chứng theo phạm vi đã giao | Diff và hai kết luận về hành vi theo spec và chất lượng triển khai |
| Nhiều lát cắt có thứ tự phụ thuộc | Chốt hợp đồng trước. Giao từng lát theo thứ tự và bàn giao đầu ra cho lát sau | Hợp đồng và bằng chứng theo revision của từng lát |
| Hai đầu việc thực sự độc lập | Khi đã được giao phối hợp, có thể điều tra hoặc review song song trên cùng đầu vào. Nếu cả hai cần ghi, tách vùng sở hữu và dùng worktree riêng khi cần | Hai báo cáo hoặc diff riêng. Chạy lại kiểm tra tích hợp trên bản đã ghép |

Với mỗi lượt giao, dùng [mẫu task](templates/task.md) để ghi mục tiêu, acceptance ID, base hoặc phạm vi hiện tại, đường dẫn cần đọc, quyền sửa, chủ file, phép kiểm tra và đầu ra. Chỉ đưa bối cảnh cần cho phần việc. Người nhận báo một trong ba trạng thái:

- **Đã xong.** Có diff hoặc đầu ra và bằng chứng. Ghi riêng rủi ro còn lại cùng tác động lên việc tiếp theo.
- **Thiếu thông tin.** Nêu spec, hợp đồng, revision hoặc dữ liệu cần bổ sung và phần vẫn có thể làm.
- **Bị chặn.** Ghi điều kiện đã thử, bằng chứng và việc cần để tháo gỡ.

## Từ khám phá đến vận hành

Khi lựa chọn kỹ thuật còn phụ thuộc vào paper, benchmark hoặc dự án bên ngoài, giao một lượt [Researcher](research-agent.md) để so bằng chứng và đề xuất pilot. PM gửi tiêu chí và phạm vi, Researcher báo bằng chứng có thể đổi quyết định, rồi PM phản hồi phần cần kiểm chứng tiếp. Kết quả giúp Software Engineer lập kế hoạch hoặc thực hiện phép thử.

1. **Project Manager** xác định tác vụ, outcome và ca nghiệm thu khi cần làm rõ yêu cầu sản phẩm. **UI/UX** vào khi cần làm rõ trạng thái, tương tác hoặc playback. Với quyết định tốn chi phí hoặc khó đảo ngược, thử giả định gây rủi ro cao trước.
2. **Software Engineer** chốt hợp đồng và chia lát cắt. Trong Codex, khi cần lập kế hoạch trước triển khai, chủ phiên có thể dùng Plan mode với spec hoặc brief làm đầu vào. Khi cần thiết kế riêng, dùng `architecture-plan` để bàn giao quyết định, phụ thuộc và cách kiểm tra. Mỗi lát cắt dùng một người chịu trách nhiệm sửa và một đầu ra có thể xác minh.
3. **Software Engineer** triển khai, tự kiểm tra và gửi phạm vi diff, fixture, lệnh và quan sát. Với giao việc lập trình thông thường trong Codex, `worker` có thể thực hiện theo brief. Gọi role dự án khi cần áp dụng hợp đồng timeline/evidence hoặc bàn giao độc lập cho QA. Với hồi quy có runner, dùng ca đối chứng chứng minh hành vi cũ sai rồi chạy lại trên bản sửa.
4. **QA** đánh giá hành vi theo spec. Khi cần review chất lượng, dùng thêm trục caller, hợp đồng, lỗi và khả năng bảo trì trong `verify-change`. Hai trục có thể được kiểm tra trong một lượt độc lập. Nếu có phát hiện, xác nhận hoặc tái hiện, chuyển lại người sở hữu và kiểm tra phần bị tác động sau sửa. Khi thiếu điều kiện hoặc lượt sửa tiếp theo không tạo bằng chứng mới, ghi phần còn mở và điều kiện để tiếp tục.
5. **DevOps** đối chiếu bằng chứng QA với revision của artifact khi có đích phát hành. **SRE** xác định tín hiệu dừng và cách chứng minh phục hồi qua query/evidence khi có môi trường chạy. Trước quyết định phát hành, chạy lại các kiểm tra chung trên bản đã ghép và đánh dấu phần chưa có môi trường.

### Áp dụng cho M1

Chốt trên cùng fixture và hợp đồng từ [spec 001](specs/001-search-by-appearance.md). Sau đó Software Engineer có thể làm đường query trong khi QA thiết kế ca đối chứng AC-02/03, nếu hai lượt có vùng làm việc độc lập và không thay đổi fixture chung. Kiểm chứng độc lập chỉ diễn ra sau khi có bản chạy được. Khi review kết quả, đánh giá riêng **spec** (match đồng thời, `unknown`, coverage, scope) và **chất lượng triển khai** (caller, dữ liệu cũ, điều kiện lỗi và tái lập). Với scaffold, bàn giao phần đã thiết kế và ghi rõ phần chưa chạy.

## Nơi lưu đầu ra

- Spec giữ hành vi quan sát được và acceptance ID. Architecture giữ ranh giới module và hợp đồng dữ liệu.
- ADR trong [decisions/](decisions/) giữ bối cảnh, lựa chọn và hệ quả của một quyết định có tuổi thọ dài, cùng liên kết tới ADR thay thế nếu có.
- Kế hoạch cần theo dõi trong repo đặt ở [.claude/plans/](../.claude/plans/). Issue, PR hoặc bản sao của [mẫu task](templates/task.md) có thể làm đầu mối cho công việc ngắn hơn. Khi kế hoạch đã có ở một nơi, các nơi khác dẫn đến bản đó.
- Đặt log đầy đủ và artifact cục bộ ngoài Git. Tóm tắt số đo và điều kiện tái lập trong issue, PR hoặc tài liệu dự án nếu chúng ảnh hưởng quyết định.

Khi tiếp quản một task, đối chiếu branch, diff và spec trước khi dùng kết quả kiểm tra từ phiên trước. Nếu commit hoặc fixture thay đổi, chạy lại kiểm tra liên quan. Với một diff cần review, dùng skill `$verify-change` theo [hướng dẫn Codex](agent-setup.md#dùng-trong-codex).
