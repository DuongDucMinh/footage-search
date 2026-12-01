# Trạng thái tra soát và mở bằng chứng

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Trạng thái tra soát và mở bằng chứng
    A["Người dùng chọn nguồn và tìm"] --> B["Đợi response của lựa chọn hiện tại"]
    B --> C{"Kết quả và coverage?"}
    C -->|Có match| D["Hiện kết quả và giới hạn nếu có"]
    C -->|Chưa có match| E["Hiện trạng thái theo mức bằng chứng"]
    D --> F["Mở player tại source và offset"]
    F --> G{"Seek thành công?"}
    G -->|Có| H["Trả về ngữ cảnh khi đóng"]
    G -->|Lỗi| I["Giữ lựa chọn để thử lại"]
```

Đối chiếu [spec](../../docs/specs/001-search-by-appearance.md) và response thực tế trước khi viết copy. Bảng dưới mô tả các trạng thái thiết kế khi có giao diện.

| Điều UI nhận được | Thông tin và hành động |
| --- | --- |
| Đang tải truy vấn | Giữ nguồn và query đang xử lý. Thông báo cập nhật trạng thái cho công nghệ hỗ trợ khi thích hợp |
| Có match kèm evidence | Hiển thị thuộc tính xác nhận, nguồn và offset từ đầu video. Mở đúng nguồn và seek đúng offset |
| Có match và coverage một phần | Giữ các match đã xác nhận, đồng thời nêu giới hạn phạm vi đã phân tích |
| Chưa có match, coverage đủ | Nêu chưa tìm thấy trong phạm vi đã phân tích |
| Chưa có match, coverage thiếu hoặc quan sát thiếu thuộc tính | Nêu nguyên nhân theo dữ liệu API cung cấp. Với che khuất, dùng cách diễn đạt như “chưa đủ bằng chứng” |
| Truy vấn lỗi hoặc video không mở được | Giữ nguồn, query và trạng thái trước lỗi. Với lỗi mở video, giữ mục và mốc đã chọn để thử lại |

Trong đặc tả UI, ghi rõ phần nào là dữ liệu thật và phần nào là nội dung minh họa. Nếu UI cần thêm lý do hoặc bằng chứng chưa có trong response, ghi phụ thuộc hợp đồng. Khi bàn giao, chỉ rõ màn hình nào dùng bảng, danh sách hoặc player, hành vi của chúng ở viewport hẹp và focus tại điểm chuyển giữa hai trạng thái.

Khi review giao diện, thử thao tác chỉ bằng bàn phím, focus hiển thị và quay về đúng nút mở khi đóng dialog, nhãn có nghĩa cho nút evidence, và nội dung đọc được khi thu hẹp viewport. Kiểm tra thông báo trạng thái và thông tin biểu thị bằng chữ khi màu sắc đi kèm một trạng thái. [WCAG 2.2](https://www.w3.org/TR/WCAG22/), [Web Interface Guidelines](https://github.com/vercel-labs/web-interface-guidelines).

Với player, kiểm tra cả trường hợp mở evidence từ bàn phím và khi video tải chậm. Khi đóng, trả focus về kết quả đã mở nếu mục còn tồn tại, hoặc về phần kết quả nếu query đã đổi. Khi có query mới hoặc đổi nguồn trong lúc request cũ chưa xong, chỉ dùng dữ liệu đáp ứng lựa chọn hiện tại. Bàn giao cách xác định trạng thái này từ luồng đang dùng.
