# Xem trực tiếp: khung người và khớp mô tả tạm thời

[Bắt đầu thu camera](setup.md#dùng-trong-demo) · [Chạy hoàn toàn local](partner-local-setup.md#5-tùy-chọn-camera-trực-tiếp-cũng-chạy-hoàn-toàn-local) · [Kiến trúc](architecture.md#camera-trực-tiếp-trong-cùng-ứng-dụng) · [Spec LIVE-29](specs/004-live-camera-demo.md#10-overlay-người-trong-lúc-thu-live-29)

**Live view** là phần xem trước trong **Kho video → Thu trực tiếp**. Nó vẽ khung quanh người mà detector đang theo dõi và có thể tô xanh người khớp mô tả ngoại hình. Đây là tín hiệu **tạm thời trong lúc thu**, không thay cho kết quả **Tra cứu** có mốc bằng chứng và snapshot đã công bố.

## Sử dụng

1. Khởi động app và backend live theo hướng dẫn cho [máy partner](partner-local-setup.md#5-tùy-chọn-camera-trực-tiếp-cũng-chạy-hoàn-toàn-local) hoặc [Mac/VPS của chủ dự án](live-startup.md). Mở **Kho video → Thu trực tiếp**.
2. Nhập **Khu vực**, **Mã camera**, bấm **Kết nối camera** và cấp quyền khi trình duyệt hỏi. App thu video không có âm thanh; chỉ thao tác kết nối mới mở camera.
3. Đợi khung **trắng** xuất hiện quanh người được phát hiện. Có thể xem dòng đặc điểm Qwen trích từ caption trên khung và danh sách đầy đủ theo ID bên dưới ô mô tả. Lúc chưa có caption, giao diện ghi rõ **Chưa có caption cho track này**.
4. Nhập mô tả, ví dụ `người mặc áo đen`, rồi bấm **Áp dụng**. Dòng **Đặc điểm truy vấn** bên dưới cho biết điều kiện tiếng Việt và bản tiếng Anh mà Qwen đã tách. Khung **xanh lá** nghĩa là caption gần đây của *chính người đó tại một mốc* hỗ trợ đủ điều kiện theo luật xác minh nhanh.
5. Bấm **Dừng thu** khi xong. Phiên đã thu vẫn ở Kho video; dùng tab **Tra cứu** để tìm trên dữ liệu được công bố và mở ảnh/video bằng chứng.

| Tín hiệu | Ý nghĩa |
| --- | --- |
| Khung trắng · `Người` | YOLO/ByteTrack vừa phát hiện một người; **chưa kết luận** người đó khớp câu tìm. |
| Khung xanh lá · `Khớp tạm` | Caption hoàn tất mới nhất của track đủ mọi điều kiện tại **cùng một quan sát**, không bị mơ hồ do khung người khác chồng lên. Caption còn trong cửa sổ khớp. |
| `wearing black shirt` trên khung/danh sách | Fact tách từ caption Qwen cho track này; không có nghĩa Qwen vừa xem frame hiện tại hoặc fact đã được kiểm chứng bằng ảnh. |
| `caption N giây trước` | Fact vẫn được hiển thị để tham khảo dù đã cũ; caption quá hạn **không** giữ khung xanh. |
| `Có thể lẫn người` | Crop có vùng chồng với người khác; fact có thể không thuộc đúng người được đánh khung, nên không dùng để tô xanh. |
| `Chưa có caption cho track này` | Chưa có observation hoàn tất cho đúng ID hiện tại; có thể đang chờ Qwen/media, candidate bị bỏ, hoặc tracker vừa đổi ID. Không đồng nghĩa người đó **không** có đặc điểm. |

## Đường đi của dữ liệu

```mermaid
flowchart LR
    C["Camera trong trình duyệt"] --> V["Video thu và preview"]
    C -->|"JPEG tối đa khoảng 3 FPS"| D["YOLO người + ByteTrack trên máy local"]
    D -->|"BBox + track ID"| B["Khung trắng trên preview"]
    D -->|"Crop được chọn, không phải mọi frame"| Q["Qwen tạo caption trên backend live"]
    Q --> F["Observation + facts theo track và mốc"]
    P["Câu mô tả"] -->|"Qwen tách điều kiện khi Áp dụng"| R["Luật khớp nhanh"]
    F --> R
    R -->|"Đủ điều kiện cùng mốc và còn mới"| G["Khung xanh lá tạm thời"]
    F -->|"Fact mới nhất, kèm tuổi"| B
```

Browser lấy ảnh mẫu cách nhau ít nhất 333 ms và không giữ nhiều request frame đồng thời. Detector dùng lớp **người**; ByteTrack cấp ID trong phạm vi một phiên và một thế hệ pipeline. Nếu detector chậm, chỉ frame mới nhất được giữ để xử lý; không có cam kết phân tích đủ mọi frame. Video MediaRecorder được gửi theo luồng riêng, không phải tập ảnh JPEG lấy mẫu. [Mã capture](../footage_search/static/app.js) · [Pipeline detector](../footage_search/live/pipeline.py) · [Media live](../footage_search/live/media.py).

Caption được **xét chọn** ở crop đầu đủ điều kiện của mỗi track, rồi không sớm hơn `LIVE_TRACK_REFRESH_MS` (mặc định 6 giây) sau crop đã nhận. Đây là khoảng cách **tối thiểu**, không phải lịch bảo đảm: crop nhỏ, queue, quota, media chưa đến, thời gian chạy Qwen hoặc track mới đều có thể khiến caption đến muộn hay không xuất hiện. Ngân sách chọn candidate mặc định là `LIVE_CANDIDATE_RATE=2` crop/giây và `LIVE_CANDIDATE_BURST=1` trên cả phiên; nó khác nhịp detector 3 FPS. [Bộ chọn crop](../footage_search/live/pipeline.py) · [Scheduler Qwen](../footage_search/live/scheduler.py).

Khi bấm **Áp dụng**, backend gọi Qwen để tách câu tìm **một lần** thành các cặp điều kiện Việt–Anh. Mỗi lượt polling sau đó lấy caption hoàn tất mới nhất cho **các track đang có bbox**, kể cả observation `version=0` chưa công bố và kể cả caption đã cũ. Đường tô xanh chỉ dùng luật kiểm tra fact với `verify_limit=0`; không gọi Qwen chấm lại từng caption. Nhiều fact phải cùng thuộc **một observation**; áo đen ở mốc A và túi ở mốc B không ghép thành một lần khớp. [API preview](../footage_search/live/routes.py) · [Luật xác minh](../footage_search/retrieval.py).

## Các ngưỡng thời gian

Ba hằng số ở đầu [app.js](../footage_search/static/app.js) điều khiển **chỉ phần hiển thị preview**:

| Hằng số | Giá trị hiện tại | Tác dụng |
| --- | ---: | --- |
| `LIVE_DETECTION_STALE_MS` | 1.500 ms | Xóa khung nếu không có kết quả detector mới; không dừng camera. |
| `LIVE_MATCH_STALE_MS` | 15.000 ms | Giới hạn tuổi caption được tô xanh; cùng giá trị dùng để hỏi backend và để vẽ khung. |
| `LIVE_CAPTION_AGE_LABEL_MS` | 10.000 ms | Bắt đầu hiện nhãn tuổi caption; không quyết định khớp. |

Thay đổi các hằng số này **không làm Qwen caption thường xuyên hơn**. Tăng `LIVE_MATCH_STALE_MS` sẽ giữ khung xanh lâu hơn trên bằng chứng cũ; giảm nó có thể làm khung trắng trở lại trước khi caption kế tiếp kịp hoàn tất. Caption cũ vẫn có thể hiện trong dòng fact, nhưng không được coi là bằng chứng mới cho frame đang xem. Detector được hỏi khoảng 333 ms/lượt; danh sách caption/khớp được hỏi khoảng 1 giây/lượt. Các số là cấu hình demo, không phải cam kết độ trễ thực tế.

## Khi giao diện không như mong đợi

| Hiện tượng | Cách hiểu và kiểm tra |
| --- | --- |
| Không có khung | Kiểm tra camera còn mở, detector/model weights và lỗi trong panel live. Nếu detector không cập nhật quá `LIVE_DETECTION_STALE_MS`, khung cũ bị xóa để tránh đặt sai vị trí. |
| Có khung trắng nhưng không có caption | Đợi Qwen và media hoàn tất; kiểm tra trạng thái đã ghi/đã tải, queue và lỗi backend. Track ID mới sẽ không tự kế thừa caption của ID trước. |
| Có fact nhưng khung không xanh | Fact có thể đã cũ, không đủ mọi điều kiện, `unknown`, hoặc crop chồng người. Đọc tuổi caption và dòng **Đặc điểm truy vấn**; fact riêng lẻ không chứng minh khớp cả câu. |
| Khung xanh rồi trắng dù ngoại hình không đổi | Caption quá hạn, caption mới nhất không còn hỗ trợ câu tìm, ID đổi hoặc backend tạm lỗi. **Trắng không chứng minh không khớp**; đó là trạng thái chưa đủ bằng chứng tạm thời. |
| Báo backend chưa hỗ trợ hiển thị đặc điểm | App/frontend mới đang nói chuyện với backend live cũ. Đồng bộ source và khởi động lại **đúng backend của phiên do mình quản lý** sau khi phiên đang thu an toàn kết thúc; không dừng Ollama, VM hay phiên của người khác chỉ để sửa preview. [Hướng dẫn khởi động](live-startup.md). |

**Giới hạn:** preview không thay thế search đã công bố, không xác nhận tính đúng của caption bằng ảnh, không suy `false` từ việc thiếu fact, và không đảm bảo track ID bền khi tracker mất dấu. Với kết luận cần kiểm tra, dùng **Tra cứu → thẻ kết quả → ảnh/video bằng chứng**. [Định nghĩa evidence và snapshot](architecture.md#camera-trực-tiếp-trong-cùng-ứng-dụng).
