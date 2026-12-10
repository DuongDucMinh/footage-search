# Spec 003 · Caption ngoại hình và tra cứu hybrid

Trạng thái **đã triển khai và đang đánh giá pilot**. Tiêu chí dưới đây dùng để đánh giá và chọn cấu hình. [Báo cáo benchmark](../benchmark-hybrid.md) ghi kết quả và điều kiện đổi mặc định. [Spec 002](002-local-multi-camera-mvp.md) giữ hành vi thẻ và player của MVP.

## Mục tiêu

Giảm công việc Qwen phải làm mỗi lần tra cứu tiếng Việt, đồng thời giữ kết quả khớp một phần và bằng chứng tại đúng mốc. So BM25, dense và hybrid trên cùng dữ liệu và giải thích được mỗi mốc đi qua bước nào.

## Caption và bằng chứng

- Caption mới ghi đặc điểm nhìn rõ của người đang theo dõi, gồm trang phục, tóc/râu và sắc độ da khi hình ảnh đủ rõ, cùng vật có quan hệ trực quan với họ. Đây là mô tả bề ngoài nhìn thấy, không suy ra chủng tộc hay sắc tộc. Bỏ cảnh nền, đồ vật chỉ nằm gần người, chi tiết phỏng đoán và câu liệt kê vật vắng mặt như “không đội mũ”. Chỉ chuẩn hóa `blond/blonde` thành `yellow` trong ngữ cảnh `hair`; màu vàng của trang phục giữ nguyên nghĩa riêng.
- Giữ mô tả tiếng Anh dạng mở. Thử một đặc điểm trên mỗi dòng dạng `wearing | blue jeans` hoặc `holding | smartphone`. Python đọc từng dòng và dùng trực tiếp làm chunk. JSON ngắn là phương án so sánh về độ ổn định và chất lượng. Nội dung của một quan sát vẫn gắn với một `evidence_id`.
- **Khớp** khi có bằng chứng cho cả vật, thuộc tính và quan hệ được yêu cầu. **Không khớp** khi có bằng chứng trực tiếp về đặc điểm trái mô tả của cùng đối tượng, ví dụ áo khoác xanh khi tìm áo khoác đỏ. **Chưa xác minh** khi thiếu thông tin hoặc bị che. Caption thiếu mũ dẫn tới chưa xác minh điều kiện về mũ.

## Hành vi tra cứu

- Lọc theo khu vực, camera, clip, giờ ghi và lần xử lý đã công bố. Tách câu tiếng Việt thành các điều kiện, giữ các từ bổ nghĩa cùng vật. Giữ cả nhãn tiếng Việt và điều kiện tiếng Anh chuẩn hóa để thử hai đường dense.
- Truy xuất ứng viên cho từng điều kiện và hợp theo `evidence_id`. Điểm BM25 hoặc cosine dùng để xếp ứng viên. Xác minh bằng quy tắc nếu đoạn trích đủ rõ. Chỉ đưa Qwen đọc caption gốc khi ngữ cảnh có thể giải quyết một điều kiện còn bỏ ngỏ. Điều kiện thiếu bằng chứng hoặc vượt ngân sách giữ trạng thái chưa xác minh.
- Với mô tả chung kiểu “mặc đồ trắng” được chuẩn hóa thành `wearing white clothing`, một món trang phục đang mặc và có màu trắng rõ trong cùng fact đủ làm bằng chứng cho điều kiện chung này; không suy ra cả bộ đồ đều trắng. Mũ, túi, màu của đồ vật khác, chi tiết bị che hoặc thuộc người khác không đủ làm bằng chứng; không suy ra `mismatch` chỉ vì các món nhìn thấy có màu khác.
- “Xanh” không chỉ định sắc màu là nhóm blue/green, gồm navy/azure và teal/cyan/turquoise. Nếu người dùng nêu rõ xanh lá/lục hoặc xanh dương/da trời/nước biển thì giữ đúng nhóm đó; không tự thêm hoặc bỏ từ chỉ màu khi dịch. Màu, loại vật và quan hệ vẫn phải nằm trên cùng fact; màu của mũ không chứng minh màu áo. Áo chỉ đang cầm không chứng minh đang mặc. Caption mơ hồ hoặc nhiều màu chưa phân định giữ `unknown`.
- `Mug` là một loại `cup`: truy vấn cầm cốc (`holding cup`) tìm được fact `holding mug`, giữ màu và các bổ nghĩa. Chiều ngược lại không được suy ra: `cup` chung không chứng minh loại mug có tay cầm. Cốc trên bàn hoặc chỉ ở gần tay không chứng minh quan hệ cầm. Từ đồng nghĩa áp dụng cả truy xuất ứng viên lẫn xác minh.
- Tính phần trăm từ số điều kiện khớp tại cùng mốc, rồi chọn mốc tốt nhất của track theo spec 002. Nếu chỉ kiểm tra shortlist, trạng thái kết quả phải phản ánh phạm vi đã xác minh khi không tìm thấy thẻ.
- Với crop tại một mốc mà bounding box của người khác chồng lấn ít nhất 50% diện tích bounding box mục tiêu, không xác minh thuộc tính nào từ caption tại mốc đó; giữ `unknown`. Khi các mốc cùng track đều khớp, ưu tiên ảnh bằng chứng có bounding box ít bị chồng lấn, không sát biên khung hình và đủ lớn để người dùng kiểm tra. Đây là tiêu chí chọn ảnh bằng chứng, không dùng để nối danh tính hoặc mượn thuộc tính giữa các mốc.
- Truy vấn cặp dùng ý định từ nhãn tiếng Việt, không dùng phép dịch `cặp` đơn lẻ thành `pair`. Cặp chung mở rộng có kiểm soát sang `backpack`/`rucksack`, `schoolbag`, `briefcase` và `bag`/`tote`/`duffel`/`shoulder bag`; `cặp tài liệu` chỉ tìm `briefcase`, còn `ba lô` chỉ tìm `backpack`/`rucksack`. Loại túi giấy, túi nhựa, túi mua sắm và vali khỏi nhóm cặp. `mang cặp` chấp nhận `holding`, `carrying` hoặc `wearing`; `cầm`/`xách` cần fact `holding` hoặc `carrying` nêu tay/tay cầm; `đeo` cần `wearing` hoặc fact `carrying` nêu dây/vai/lưng. Màu, loại và quan hệ phải khớp trên cùng fact. Nếu thiếu bằng chứng, giữ `unknown`.
- Với truy vấn thuộc nhóm cặp, shortlist được nâng tối đa 200 quan sát (hoặc toàn bộ phạm vi nếu nhỏ hơn), không đổi giới hạn mặc định của truy vấn khác. Kết quả còn bị cắt phải báo coverage chưa đầy đủ; shortlist rộng hơn không khẳng định recall đầy đủ.

Bản thử thủ công dùng BM25 theo đặc điểm, prompt `free_target` và khoảng cách tối thiểu 6 giây giữa hai caption cùng track. Mỗi caption vẫn mô tả ảnh tại chính mốc lấy mẫu. Dùng `FOOTAGE_CAPTION_INTERVAL=4` để đối chiếu độ bao phủ với cấu hình 004.

## Nghiệm thu pilot

| ID | Ca kiểm tra | Kết quả quan sát được |
| --- | --- | --- |
| CAP-01 | Crop có áo, túi đang mang, vật trên bàn và vùng bị che | Caption ghi thuộc tính nhìn rõ gắn với người. Vật trên bàn và thuộc tính suy đoán không đi vào chỉ mục. |
| CAP-02 | Sinh caption trên cùng nhóm crop với văn bản tự do, từng dòng và JSON ngắn | Có số đo độ bao phủ, số đặc điểm sai, tỷ lệ parse và thời gian. Định dạng được chọn tạo chunk bằng code, có đường xử lý khi đầu ra lỗi. |
| CAP-03 | Caption tự do có câu “The person has blond hair.” và truy vấn “yellow hair” | Tạo fact `appearance` để chunk retrieval tìm được; blond/blonde chỉ đồng nghĩa yellow khi đi với hair. |
| CAP-04 | Caption tự do nêu tóc, râu hoặc sắc độ da nhìn rõ | Parser lưu chúng dưới `appearance`; đặc điểm bị che hoặc không rõ không được phỏng đoán. |
| CAP-05 | So sánh crop-only với `scene_marked`: cùng frame toàn cảnh có bbox mục tiêu đánh dấu cộng crop tại 16.333 và các mốc khác | Đây là pilot opt-in, không đổi mặc định. Đo riêng gán nhầm đặc điểm người cạnh và giữ lại đặc điểm đúng; bbox trên ảnh toàn cảnh chỉ gợi ý định vị, không chứng minh pixel ownership. |
| RET-01 | Chạy BM25, dense và hybrid trên caption nguyên vẹn và chunk | Báo cáo theo cùng tập dữ liệu, điều kiện và ngân sách. Ghi mốc đúng bị mất ở bước nào. |
| RET-02 | Dùng cùng cụm tiếng Anh trong chỉ mục và truy vấn tiếng Việt có màu, loại vật và quan hệ | So dense nhận điều kiện Việt với dense nhận điều kiện Anh. Nhánh BM25 dùng điều kiện tiếng Anh và biến thể từ khóa phù hợp. |
| RET-03 | Thử vật ở nền, đảo màu giữa hai vật, che khuất và hai đặc điểm rời mốc | Mốc bị che vẫn là chưa xác minh. Bằng chứng từ hai mốc hoặc hai người không tạo thẻ khớp đầy đủ. |
| RET-04 | Chạy ca rõ, ca cần nối ngữ cảnh và ca vượt ngân sách | Ca rõ được chấm bằng quy tắc. Lượt xác minh dùng đúng caption/mốc, có đoạn trích đối chiếu được. Số lượt gọi nằm trong ngân sách cấu hình. |
| RET-05 | Tìm mũ trắng với mũ đen có logo trắng, khăn trắng, mũ trắng cùng người và mũ trắng chỉ đang cầm | Màu phải gắn với chính mũ và đúng quan hệ. Mũ đen có logo trắng là không khớp. Chi tiết thuộc vật khác hoặc thiếu bằng chứng là chưa xác minh. Cả exhaustive và đường có truy xuất áp dụng quy tắc. |
| RET-06 | Tìm “bé gái mặc váy đỏ” khi caption mô tả người chung chung, người lớn, đối tượng khác hoặc mô tả trực tiếp người đang theo dõi | Điều kiện “bé gái” cần mô tả rõ đối tượng đang theo dõi tại chính mốc bằng chứng. Các trường hợp thiếu căn cứ giữ trạng thái chưa xác minh, kể cả khi Qwen chấm khớp. Nếu chỉ có váy đỏ được xác minh, thẻ chỉ tính điều kiện đó. |
| RET-07 | Hai detection của người khác chồng lấn trong crop, còn mốc khác của track có bằng chứng riêng không chồng lấn | Mốc chồng lấn không tạo match; thẻ chọn ảnh từ mốc có bằng chứng riêng rõ hơn. Không kết hợp điều kiện giữa các mốc. |
| RET-08 | Áo xanh chung với áo green/blue/navy/teal; áo xanh lá/dương cụ thể; mũ xanh nhưng áo đỏ; áo đang cầm | Xanh chung nhận nhóm màu; màu cụ thể giữ phạm vi riêng. Không mượn màu từ vật khác hoặc quan hệ khác; nhiều điều kiện vẫn cần cùng mốc. |
| RET-09 | Cầm cốc với `holding mug`, `holding cup`, màu trái yêu cầu và cốc trên bàn | Cup tìm được mug theo một chiều, đủ màu/quan hệ trên cùng fact; mug không tự khớp cup chung. Đồ nền và thiếu bằng chứng không tạo match. |
| BAG-01 | Truy vấn `cặp` và caption về `a pair of sunglasses` hoặc `a pair of pants` | Không trả thẻ kính/quần do nghĩa đếm của `pair`; tìm trong nhóm vật cặp/túi. |
| BAG-02 | `mang cặp` với fact `holding a briefcase`, `carrying a backpack`, `wearing a backpack` và `carrying a bag in hand` | Chấp nhận các fact thuộc loại cặp/túi, cùng mốc; loại túi giấy/nhựa/mua sắm và vali. |
| BAG-03 | `cặp tài liệu`, `ba lô`, `cặp sách` | Cặp tài liệu chỉ khớp briefcase; ba lô chỉ backpack/rucksack; cặp sách khớp schoolbag/backpack. |
| BAG-04 | `cầm`/`xách`, `đeo`, `đeo sau lưng` cùng các fact có/thiếu tay cầm, dây đeo hoặc vị trí lưng | Quan hệ cụ thể cần đúng bằng chứng; fact chỉ nêu đang mang chung giữ `unknown`. |
| BAG-05 | Truy vấn cặp trên tập có trên 50 ứng viên | Shortlist cặp tối đa 200; trace ghi giới hạn, coverage báo partial nếu scope lớn hơn shortlist. |
| OBS-01 | Xem trace cho một lần tạo chỉ mục và một truy vấn | Có thể truy vết thời gian, đầu vào đã lọc, ứng viên mỗi nhánh, lý do loại, kết luận và số lượt gọi model. |

Khi kiểm tra CAP-01, xem caption thô trước khi tách facts. Ghi riêng trường hợp VLM nhắc vật nền đúng vị trí và trường hợp VLM gán sai quan hệ của vật với người. Đối chiếu thêm facts và thẻ để biết lỗi có tới chỉ mục hoặc kết quả hay không. Với RET-02, lần đo có `--debug-inputs` có thể lưu cặp điều kiện Việt–Anh thực tế và quyết định theo mốc để phân biệt lỗi tách câu với lỗi truy xuất hoặc xác minh.

[Kế hoạch pilot](../../.claude/plans/hybrid-search-pilot.md) mô tả ma trận thử nghiệm, giới hạn mặc định để bắt đầu và điều kiện chuyển đường tìm kiếm.
