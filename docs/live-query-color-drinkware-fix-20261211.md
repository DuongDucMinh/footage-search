# Truy vấn cốc và màu xanh · 11/12/2026

## Nguyên nhân đã xác minh

Trên app đang chạy, “người cầm cốc” trả 0 kết quả dù cả hai phiên live đều được tìm. Snapshot readonly TRO-2 có 2 observations tại 25.458 ms và 31.458 ms ghi rõ `holding` với `mug`. Mốc ảnh người dùng là 31.374 ms, gần observation thứ hai 84 ms. Facts đã giữ quan hệ đúng; lỗi không nằm ở ingest hay thiếu caption. Parser thật trả `holding a cup`, trong khi BM25 và quy tắc từ vựng cũ không nối `cup` với `mug`.

“Người mặc áo xanh đeo tai nghe” trả 5 thẻ TRO-1, mỗi thẻ chỉ khớp tai nghe, còn áo bị đánh mismatch dù chính caption nêu `green shirt`. “Xanh” chung bị dịch thành riêng `blue`, trong khi yêu cầu người dùng xác nhận nhóm xanh gồm cả xanh lá và xanh dương.

## Bản sửa

- `color_intent.py` giữ tiếng Việt làm căn cứ cho xanh chung hoặc cụ thể; bảo toàn qualifier từ query khi model tự thêm/bỏ sắc màu. Xanh chung tạo các lựa chọn blue/green/teal/cyan/turquoise; navy/azure chuẩn hóa về blue. Có binding theo vật cho câu gồm màu chung và màu cụ thể.
- Retrieval dùng các lựa chọn trong BM25 và dense, nhưng xác minh từng lựa chọn trên cùng fact, đúng loại vật và quan hệ. Không ghép áo ở mốc này với tai nghe ở mốc khác. Xanh lá và xanh dương giữ nhóm riêng. Grounding/exhaustive dùng cùng quy tắc, không để model tùy ý thu hẹp nhóm màu.
- Mug bổ sung khái niệm cup theo một chiều; query cup mở rộng từ khóa mug. Giữ màu và quan hệ trên cùng fact; không coi cup chung là mug. Grounding/exhaustive dùng quy tắc tương ứng, không suy ra cầm từ đồ vật nằm gần người.
- Fingerprint document có phiên bản lexical-v5 để dùng chuẩn hóa mới cả với chỉ mục BM25 đã tồn tại. Các dòng chỉ mục là dữ liệu dẫn xuất; caption, facts, timestamps, video và version công bố gốc không bị ghi lại. Không tái ingest hoặc gọi model ảnh cho TRO-1/TRO-2.

## Kiểm chứng

Các regression tests nằm trong `tests/test_color_intent.py` và `tests/test_drinkware_retrieval.py`, theo RET-08/09 của [spec 003](specs/003-caption-and-hybrid-search.md). Fixture giữ phân biệt cùng fact/mốc với ghép sai thuộc tính, màu cụ thể với nhóm màu và cầm với đồ nền. QA độc lập chạy `.venv/bin/python -m pytest -q`: **286 passed trong 7,31 giây**, gồm 23 color tests và 5 drinkware tests. BM25/exhaustive được kiểm chứng bằng fixture; không tải hoặc cài model mới.

## Áp dụng và kiểm tra hệ thống thật

Đã áp dụng cùng source trên app Mac và backend VPS, trong phạm vi restart app/backend đã được cho phép. Trước khi dừng, controller xác nhận không có phiên camera/upload/tác vụ đang hoạt động và drain hoàn tất. Giữ VM, Ollama và tunnel đang dùng. Lưu SQLite backup tại `~/footage-live/runtime/backups/before-color-cup-20261211.sqlite3`. Lượt khởi động app đầu gặp đường dẫn Unicode bị `ps` biểu diễn sai khi đọc môi trường; đã khôi phục bằng đường dẫn chuẩn của launcher. App/backend hoạt động bình thường tại cuối kiểm tra, controller `running`, `shutdown_requested=false`.

Kết quả qua API thật sau áp dụng:

| Truy vấn | Kết quả quan sát |
| --- | --- |
| Người cầm cốc, chọn cả TRO-1/TRO-2 | 1 thẻ TRO-2 khớp tại 25.458 ms. Hai observations cầm mug tại 25.458 và 31.458 ms thuộc cùng track; app chọn một mốc tốt nhất, không tạo hai thẻ trùng track. |
| Người mặc áo xanh đeo tai nghe | 5 thẻ TRO-1 tại 8.059 / 20.661 / 27.461 / 29.862 / 40.063 ms, cả hai điều kiện đều match: 100% thay vì 50%. |
| Người mặc áo xanh lá đeo tai nghe | Cùng 5 thẻ đều khớp 2/2. |
| Người mặc áo xanh dương đeo tai nghe | Cùng 5 thẻ chỉ khớp tai nghe: áo green là mismatch, vẫn giữ hành vi hiển thị kết quả một phần. |
| Người không mặc áo, TRO-2 | Vẫn trả 2 thẻ tại 255 và 79.464 ms, kiểm tra hồi quy bản sửa trước. |

Các truy vấn pin TRO-1 v14 và TRO-2 v22 như trước, không có warning. Thời gian đơn lẻ khoảng 0,74–0,99 giây ở lượt kiểm tra này; đây không phải benchmark hoặc cam kết tốc độ.

Chrome headless gửi trực tiếp hai truy vấn qua form của app: thẻ cầm cốc TRO-2 và 5 thẻ áo xanh/tai nghe đều hiển thị 100%, không có page error. Không mở webcam, thu phiên mới hoặc lưu screenshot riêng tư. Hash SHA-256 của bốn file source thay đổi trên VPS khớp source local đã kiểm thử. Đọc DB thật ở chế độ readonly, đối chiếu các cột gốc với backup: 2 sessions, 58 observations và 89 segments không thay đổi. Không xóa video, thay caption/facts hay tái xử lý ảnh cũ.

RET-08/09 đạt trong phạm vi suite và dữ liệu thật nêu trên. Không suy rộng thành độ phủ đầy đủ mọi vật, mọi màu hoặc toàn bộ người trong lớp; ảnh người dùng chỉ dùng làm căn cứ điều tra, không đưa vào Git.
