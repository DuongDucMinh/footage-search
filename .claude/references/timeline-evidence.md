# Tra cứu ngữ nghĩa timeline và bằng chứng

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Tra cứu ngữ nghĩa timeline và bằng chứng
    A["Quan sát kèm source, run, track và offset"] --> B["Lọc scope truy vấn"]
    B --> C["Đánh giá điều kiện tại cùng mốc hoặc overlap"]
    C --> D{"Tất cả điều kiện đều đúng?"}
    D -->|Có| E["Nhóm theo khóa track có scope"]
    D -->|Chưa| F["Xét unknown và coverage"]
    E --> G["Trả evidence từ quan sát khớp"]
    F --> H["Trả trạng thái theo spec"]
```

Dùng khi thiết kế truy vấn, test fixture hoặc UI trả bằng chứng. Hành vi nghiệm thu ở [spec 001](../../docs/specs/001-search-by-appearance.md).

| Trường hoặc khái niệm | Cách hiểu |
| --- | --- |
| Source / run / track | Ba thành phần để nhận diện một track trong dữ liệu. Hai lần ingest có thể sinh cùng track ID |
| Video offset | Vị trí trong timeline video nguồn dùng để seek. Unit phải có ở trường hoặc kiểu dữ liệu |
| Evidence | Tham chiếu một quan sát, frame hoặc đoạn đã hỗ trợ kết luận. Trả kèm mốc nguồn |
| Coverage | Mức độ đã phân tích của nguồn trong phạm vi query. Một vùng bị che có thể vẫn có quan sát `unknown` kể cả khi job đã phân tích xong |

Ví dụ, ở 4 s áo đỏ được xác nhận còn ba lô đen bị phủ định. Ở 12 s ba lô đen được xác nhận còn áo đỏ bị phủ định. Hai mốc cùng track vẫn cho hai kết quả `false` đối với điều kiện kết hợp. Nếu mốc 7 s có áo đỏ nhưng vai bị che, điều kiện kết hợp ở mốc đó là `unknown`.

Khi một query lọc theo nguồn, thực hiện lọc trước khi nhóm track. Trong fixture có ID trùng, dùng evidence phân biệt được để bắt lỗi lấy đúng track ID nhưng sai nguồn hoặc lần chạy. Khi làm việc với khoảng thời gian, xác định quy ước biên của kiểu interval theo hợp đồng trước khi thử giao tại đúng một điểm.
