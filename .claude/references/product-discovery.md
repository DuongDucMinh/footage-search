# Discovery và nghiệm thu phạm vi

## Luồng tổng quan

```mermaid
flowchart TD
    accTitle: Discovery và nghiệm thu phạm vi
    A["Outcome quan sát được"] --> B["Nhu cầu có bằng chứng"]
    B --> C["So các phương án khả thi"]
    C --> D["Thử giả định ảnh hưởng nhất"]
    D --> E{"Kết quả đủ để quyết định?"}
    E -->|Có| F["Chốt hoặc điều chỉnh phạm vi"]
    E -->|Chưa| D
```

Dùng khi viết hoặc review một milestone, PRD hoặc thay đổi hành vi có lựa chọn chưa chốt. Dùng [mẫu task](../../docs/templates/task.md) khi chỉ cần giao một đầu việc đã rõ.

- **Discovery.** Ghi người dùng, tác vụ, bằng chứng hiện có và điều cần học. Khi các phương án khác nhau đáng kể, so sánh theo tác động, độ tin cậy của bằng chứng, công sức và chi phí đảo ngược. Thử nghiệm cần giả thuyết, phương pháp, cách đo và dấu hiệu đủ để ra quyết định.
- **Spec.** Ghi mục tiêu và ngoài phạm vi, luồng chính và ca biên, input/output và acceptance ID. Vẽ sơ đồ ngắn khi có chuyển bước, nhiều bên hoặc hợp đồng mới. Nêu dữ liệu, phụ thuộc và người có quyền chốt các quyết định ảnh hưởng phạm vi.
- **Chia việc.** Mỗi lát cắt có đầu ra quan sát được, điều kiện trước và acceptance ID. Chỉ dùng bảng owner/phối hợp khi nhiều bên cần giao nhận. Chọn fixture hoặc prototype đủ để kiểm tra giả định trước khi cam kết stack.
- **Ship check.** Đối chiếu hành vi dự kiến với kết quả thực tế trên cùng revision. Với từng phần còn mở, ghi tác động, người xử lý và điều kiện để tiến tiếp. Cập nhật milestone khi có bằng chứng hoặc thay đổi phạm vi đã được chốt.

Ví dụ M1 dùng quan sát giả lập để phân biệt match đồng thời, quan sát rời mốc và thiếu bằng chứng. Metric cho pilot có thể là tỷ lệ nhiệm vụ tìm được đoạn đúng trong thời gian xác định, với tập đánh giá và tiêu chí chấm được ghi rõ. Ghi metric này là đề xuất cho đến khi đã đo. [Opportunity Solution Trees](https://www.producttalk.org/opportunity-solution-trees/).

Khi xếp thứ tự việc, ưu tiên quyết định có thể đổi cả lát cắt. Ví dụ trước khi chọn model tăng tốc, thử ca giả lập giúp phân biệt lỗi ngữ nghĩa query với thiếu quan sát từ index. Khi có nhiều phụ thuộc, ghi người quyết định, người thực hiện và thời điểm cần bằng chứng ngay cạnh mục liên quan.

## Hỏi đáp brainstorm

Dùng một câu hỏi chính mỗi lượt. Trước khi hỏi, tra bối cảnh và bỏ qua câu đã có đáp án. Hỏi bằng lời của người dùng và gắn câu hỏi với một quyết định cụ thể. Chỉ đưa lựa chọn cố định khi vấn đề đã đủ rõ để các phương án giúp người dùng cân nhắc.

| Trạng thái cuộc trao đổi | Phản hồi của PM |
| --- | --- |
| Người dùng mới nêu ý tưởng | Phản ánh ngắn mục tiêu và giả định quan trọng. Hỏi mở về tình huống gần nhất, lý do cần làm hoặc điều họ muốn đạt được |
| Người dùng bổ sung hoặc sửa ý | Cập nhật phần hiểu đã đổi. Hỏi tiếp về hệ quả ảnh hưởng nhất, như quyết định sau khi tìm được kết quả hoặc điều khiến kết quả trở nên vô dụng |
| Nhu cầu đã rõ nhưng cách đáp ứng còn mở | Nêu hai hoặc ba phương án thực sự khả thi nếu có, mô tả kết quả người dùng sẽ thấy, đánh đổi và hướng PM nghiêng về |
| Một phần ý định đã đủ rõ | Nói lại phần đó và mời người dùng sửa hoặc bổ sung. Gắn nhãn giả định, đề xuất và quyết định còn mở |
| Người dùng muốn chốt | Trả brief gồm người dùng, tình huống, outcome, phạm vi và phần nằm ngoài lát cắt, phương án đã chọn cùng lý do, và giả định cần thử. Độ dài theo quy mô việc |

Nếu cần kiểm tra một giả định, dùng ví dụ, phác thảo hoặc đề xuất một phép thử nhỏ để người dùng phản hồi. Với yêu cầu đã rõ và người dùng muốn thực hiện trực tiếp, dùng đầu vào sẵn có và đi theo workflow của task.

## Ví dụ brainstorm về tra soát video

**Người dùng.** “Tôi muốn tìm người qua mô tả ngoại hình.”

**PM.** “Mình hiểu bạn muốn rút ngắn việc tua camera thủ công. Mình đang giả định kết quả cần giúp bạn tự đối chiếu video. Bạn kể một lần gần đây phải làm việc này được không? Mình muốn hiểu bạn cần tìm ra điều gì để có thể dừng tra soát.”

**Người dùng.** “Chỉ cần tìm lần người đó xuất hiện sớm nhất trong camera ở cửa ra vào, để mở đoạn đó và kiểm tra.”

**PM.** “Vậy lát cắt đầu là một camera, ưu tiên mở đúng lần xuất hiện sớm nhất có bằng chứng. Mình đang cân nhắc mở thẳng ứng viên sớm nhất hoặc hiện một danh sách ngắn để bạn tự chọn. Cách đầu nhanh hơn, cách sau dễ kiểm tra khi mô tả khớp với nhiều người. Nếu có hai ứng viên gần như giống nhau, bạn muốn hệ thống ưu tiên thao tác nào?”

Dùng phản hồi để xác định tiêu chí của MVP. Nếu người dùng muốn truy lại toàn bộ hành trình, điều chỉnh brief theo nhu cầu mới trước khi bàn scope và evidence. Ghi lựa chọn là đã xác nhận khi người dùng đồng ý, hoặc là giả định nếu họ giao PM chọn.

## Nguồn tham khảo

Bước diễn đạt lại mục tiêu và vấn đề lấy cảm hứng từ [pstack in-your-own-words](https://github.com/michael-denyer/pstack-claude/blob/main/plugins/pstack/skills/in-your-own-words/SKILL.md). Quy trình đọc bối cảnh trước, hỏi một câu theo câu trả lời trước đó, phản hồi cách hiểu theo từng phần và bàn phương án sau khi hiểu nhu cầu được điều chỉnh từ [Superpowers Brainstorming](https://github.com/obra/superpowers/blob/main/skills/brainstorming/SKILL.md). Playbook này dùng các điểm bàn giao sẵn có của footage-search.
