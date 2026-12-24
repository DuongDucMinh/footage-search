# Kiểm thử và tái hiện kết quả

Cài môi trường theo [hướng dẫn thiết lập](setup.md) và chạy lệnh từ thư mục chứa `pyproject.toml`.

## Lệnh kiểm chứng

| Mục tiêu | macOS | Windows PowerShell |
| --- | --- | --- |
| Test API, media và hợp đồng tra cứu | `.venv/bin/python -m pytest -q` | `.\.venv\Scripts\python.exe -m pytest -q` |
| Benchmark fixture qua 11 cấu hình | `.venv/bin/python scripts/benchmark-hybrid.py retrieval --fixture --repeat 2` | `.\.venv\Scripts\python.exe scripts\benchmark-hybrid.py retrieval --fixture --repeat 2` |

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

## Cập nhật từ lỗi đã xác minh

Ghi lại điều kiện tái hiện, kết quả mong đợi và kết quả thực tế. Bổ sung ca kiểm thử hồi quy khi bộ test hiện có chưa phát hiện lỗi. Nếu yêu cầu thay đổi, cập nhật spec hoặc hợp đồng liên quan và ghi lệnh cùng kết quả kiểm chứng.
