# Tổng hợp quy tắc & lưu ý khi viết khóa luận (theo note của thầy)

## 1. Cấu trúc & Format chung
- Cấu trúc theo template LaTeX (khóa luận nghiên cứu hoặc khóa luận hệ thống).
- **Khóa luận** chứ không phải luận văn.
- Sang chương mới phải **chuyển trang**.
- Không viết câu dài; viết câu đủ chủ ngữ, vị ngữ; viết theo phong cách **diễn dịch** (câu đầu mô tả idea cả đoạn).
- Không dùng từ "tôi", "chúng tôi" → dùng "phương pháp đề xuất" hoặc viết bị động.
- Không sao chép từ GPT; hạn chế lạm dụng AI.
- Không viết đoạn có 1 câu; không viết đoạn quá ngắn (mỗi đoạn văn phải 3-4 câu trở lên).
- Không có dòng nào chỉ có 1 từ; thêm dấu `~` trước từ để tránh (ví dụ: `identical~conditions`).
- Hạn chế gạch đầu dòng nhiều (dễ gây rời rạc bố cục).
- Dùng `` ` `` và `"` cho ngoặc kép cho đẹp.
- Check địa chỉ trường: **VNU University of Engineering and Technology (VNU-UET), Hanoi, Vietnam**.
- Search dấu `?` trong paper và sửa lỗi render (ví dụ: `919-931. IEEE Press, ??? (2023)`).
- Không có trang bị khoảng trống lớn bên dưới.
- Có những dấu enter vô nghĩa → xóa.

## 2. Introduction (Đặt vấn đề)
- **Quan trọng nhất**: Vấn đề có làm rõ trong Introduction không? Thực nghiệm có chứng minh rõ giải pháp không? RQ1 đã đủ sức nặng chưa?
- Cần làm rõ **tại sao lại làm chủ đề này**, phải trích dẫn các nghiên cứu/hệ thống đã tồn tại.
- Cấu trúc đoạn:
  - **Đoạn 1**: Ngữ cảnh bài toán, tính cấp thiết, các giải pháp tiêu biểu (có so sánh với đa số giải pháp này trong thực nghiệm). Nêu vấn đề tồn tại (VĐ1, VĐ2). (~8 câu, có trích dẫn)
  - **Đoạn 2-X**: Mô tả VĐ1 là gì, lý do giải pháp tiêu biểu chưa giải quyết được (≥8 câu, có trích dẫn)
  - **Đoạn 2-Y**: Tương tự cho VĐ2 (≥8 câu, có trích dẫn)
  - **Đoạn 5**: Đề xuất phương pháp PPDX, tư tưởng chính, đầu vào, đầu ra, mô tả từng bước (bước nào giải quyết VĐ nào thì nói rõ)
  - **Đoạn 6**: Mô tả thực nghiệm (dataset, model, phương pháp so sánh, kết quả có số liệu so sánh)
  - **Đoạn 7**: Đóng góp (mỗi đóng góp 1 dòng): về PP, về thực nghiệm, về code/artifacts
  - **Đoạn 8**: Cấu trúc phần còn lại của báo cáo
- Phải có bảng so sánh với các hệ thống tương tự (nếu có), ghi rõ tên hệ thống.

## 3. Hình vẽ (Figures)
- Mỗi hình vẽ phải có **1 đoạn mô tả**; câu đầu tiên nói rõ đang mô tả hình nào, bảng nào.
- Nếu đoạn mô tả chỉ có 1-2-3 câu là chưa chi tiết.
- Hình vẽ phải **gần bằng chứng bên ngoài** (không để chữ trong hình gần bằng chứng bên ngoài → dễ nhìn).
- Hình vẽ cần **cô đọng**, tránh khoảng trống thừa; chữ trong khối và border phải có spacing vừa đủ.
- Hình không được mờ, xấu.
- **Caption hình nằm dưới hình**.
- Hình lấy từ paper phải có **trích dẫn ở caption**; nên tự vẽ lại.
- Label trong hình cần có text lớn (fontsize 16) để nhìn rõ khi scale.
- Hình vẽ cần đặt gần đoạn văn mô tả.
- Background trắng thay vì đen.

## 4. Bảng biểu (Tables)
- **Caption bảng nằm trên bảng**.
- Bảng cần đặt gần đoạn văn mô tả.
- Trong bảng thực nghiệm so sánh, phải **bôi đậm kết quả tốt nhất** (từng cột).
- Giá trị làm tròn bình thường 2 chữ số, nếu cần thiết mới để 3 chữ số.
- Bảng test case phải có: dữ liệu kiểm thử, giá trị cụ thể, ngày kiểm thử, người thực hiện.

## 5. Tài liệu tham khảo (References)
- Tài liệu tham khảo phải có thật (không dùng AI sinh).
- Hội nghị: ~10 cite; Tạp chí: 35-40 cite trở lên.
- (1) Trích dẫn đúng; (2) Reference phải tồn tại (search kỹ), có DOI/URL; (3) Ưu tiên cite ở hội nghị/tạp chí hơn arxiv/semanticscholar.
- Chỉ cần link DOI/URL là đủ (không cần cả 2).
- Có trích dẫn đến 2024, 2025.

## 6. Danh mục thuật ngữ
- Chỉ áp dụng cho thuật ngữ nhắc lại ≥3 lần trong khóa luận.
- Ý nghĩa thuật ngữ chỉ viết **1 câu ngắn gọn**.

## 7. Chương Phương pháp
- Trình bày tổng quan phương pháp: tư tưởng chung, thuật toán/hình mô tả tổng quan, đầu vào, đầu ra, các bước chính.
- Không mô tả quá chi tiết ở phần tổng quan; chi tiết để các phần sau.
- Tên subsection phải khớp với tên xuất hiện ở hình/thuật toán trong tổng quan.
- Nếu dùng prompt: trình bày cấu trúc prompt (instruction, context, constraints, examples, output format), nêu rõ vai trò từng thành phần, template prompt, trích dẫn chuẩn (CoT, ReAct, "Let's think step by step", OpenAI guidelines...).
- Prompt cần rõ ràng, không gây nhập nhằng, không có multiple interpretations.
- Đưa ví dụ để dễ hình dung.

## 8. Chương Thực nghiệm
- **RQ1 là quan trọng nhất**, là mục tiêu chính, phải so sánh PPDX tổng thể với baseline bằng metric quan trọng nhất.
- Các RQ khác: RQ2, ..., RQ Ablation Study, RQ Hiệu năng (bắt buộc).
- **Cấu hình**:
  - **4.1.1. Bộ dữ liệu**: làm rõ tên, tính chất, kích thước, lý do phù hợp, cite ít nhất 3 paper tiêu biểu sử dụng; nếu chỉnh sửa phải mô tả rõ; publish link GitHub.
  - Nếu tự tạo bộ dữ liệu: quy trình, tiêu chí thu thập, độ lớn, độ phức tạp, độ đa dạng, script thu thập; giải thích tại sao không dùng benchmark chung.
  - Tiền xử lý dữ liệu: loại bỏ nhiễu, mô tả "sạch" như thế nào.
  - **4.1.2. Mô hình LLM**: làm rõ dùng LLM nào, lý do, kiến trúc, số tham số, context size, train trên bộ dữ liệu nào; thử nghiệm nhiều LLM để đảm bảo tính tổng quát.
  - **4.1.2. Baselines**: mô tả PP so sánh, lý do chọn, cấu hình tham số (có tham khảo paper gốc), temperature = 0, zero-shot/few-shot, tự cài hay dùng code GitHub.
  - **4.1.3. Phương pháp đề xuất**: làm rõ cấu hình, đảm bảo tính fair với baseline.
  - **4.1.4. Metric**: liệt kê metric, nhấn mạnh dùng nhiều metric, mô tả công thức, khoảng giá trị, ý nghĩa cực đại/cực tiểu, cite nếu có.
- **Trả lời RQ**:
  - Nếu 1 Finding: Đoạn 1 nêu luận điểm (3-4 câu), Bảng/Hình mô tả kết quả (in đậm/gạch chân giá trị tốt nhất), Đoạn 2 mô tả số liệu có so sánh, Đoạn 3 giải thích lý do PP đề xuất tốt hơn và PP đối thủ tệ hơn.
  - Nếu nhiều Finding: Đoạn 1 nêu luận điểm chính, Phần 1..N mỗi finding viết độc lập.
- **Ablation Study**: xác định tác tử/module nào quan trọng nhất; xem xét đơn giản hóa hệ thống; thực hiện trong cùng điều kiện (model, hyperparameter, dataset).
  - Nếu bỏ tác tử được: disable.
  - Nếu không bỏ được: giữ lại nhưng giảm năng lực (sửa prompt về mức tối thiểu) hoặc hợp nhất với tác tử khác.
- **Hiệu năng**: thời gian chạy, kích thước prompt, chi phí $, so sánh với manual effort nếu có.

## 9. Chương Thảo luận (Discussion)
- **Threats to Validity**: External threat (LLM,...) và Internal threat (tham số, prompt, data leakage,...) — nêu rõ đã khắc phục/giảm thiểu thế nào.

## 10. Chương Nghiên cứu liên quan
- Kể theo hướng nghiên cứu, mô tả dưới dạng câu chuyện: nhóm tác giả X [ref] đề xuất PP XXX để YYY, tư tưởng là..., hạn chế là...; nhóm KKK [ref] đề xuất OOO để giải quyết...
- Kết thúc bằng đoạn **Novelty**, có thể tạo bảng so sánh.

## 11. Chương Kết luận
- **Đoạn 1**: Ngữ cảnh, tư tưởng PP đề xuất.
- **Đoạn 2**: Thực nghiệm (có số liệu, có so sánh).
- **Đoạn 3**: Hướng phát triển (nêu hạn chế và kế hoạch tiếp theo).

## 12. Abstract (Tóm tắt)
- Viết 1 đoạn duy nhất, 150-250 từ.
- Công thức: **Abstract = Introduction + Method + Experiment + Discussion**.
- Không có cite, không tham chiếu bảng/hình.
- Không mô tả chi tiết giải pháp, chỉ nêu tư tưởng chính.
- Câu 1-2: ngữ cảnh, đối tượng, vấn đề từ Introduction.
- Câu 3-4: phương pháp đề xuất, tư tưởng chính, đầu vào.
- Câu 5-N: thực nghiệm trên bộ dữ liệu nào, mô hình nào, kết quả có số liệu so sánh.
- Câu cuối: khả năng áp dụng thực tiễn.
- Tự kiểm tra 3 câu hỏi: (1) thông tin abstract có nhất quán với nội dung chính? (2) thông tin trong abstract có trong nội dung chính? (3) thông tin quan trọng có bị thiếu trong abstract không?

## 13. Tiêu đề (Title)
- Nên thực hiện sau khi viết xong Abstract.
- Mô tả đóng góp chính, đối tượng thực nghiệm, mục tiêu giải pháp.
- Tự kiểm tra 2 câu hỏi: (1) tiêu đề độc lập có đủ mô tả ngắn gọn + cụ thể? (2) có hấp dẫn người đọc?

## 14. UML
- Phải đúng ký hiệu UML (actor nối với ca sử dụng bằng đường nối, không phải mũi tên).
- Xác định đúng biên hệ thống; tác nhân không được nằm trong hệ thống.
- Lỗi phân tách ca sử dụng, lỗi sử dụng quan hệ phụ thuộc.
- Nên hợp nhất các ca sử dụng cho cùng đối tượng; giảm thiểu số ca sử dụng.
- Tham khảo các lỗi phổ biến khi vẽ UML.

## 15. Kiểm thử
- Test case phải có **dữ liệu kiểm thử** (bộ dữ liệu, giá trị cụ thể, ngày, người thực hiện).

## 16. Slide (tầm 15 slide)
- Slide không có hiệu ứng, nhiều hình, ít chữ; hình vẽ và bảng không cần caption; có đánh số trang; nhìn sáng sủa; có logo ĐHCN; trình bày 12 phút.
- **Cấu trúc slide nghiên cứu**: Tên đề tài/SV/MSV/GVHD → Mục lục → Đặt vấn đề (2-3 slides) → Kiến thức nền tảng (2-3 slides) → Phương pháp đề xuất → Thực nghiệm → Nghiên cứu liên quan (1 slide) → Kết luận (1 slide).
- **Cấu trúc slide hệ thống**: Tên đề tài → Mục lục → Đặt vấn đề (2-3 slides) → Kiến thức nền tảng (2-3 slides) → Thu thập/phân tích/đặc tả yêu cầu → Thiết kế hệ thống → Cài đặt và kiểm thử (3-4 slides) → Giao diện (4-5 giao diện quan trọng) → Kết luận (1 slide) → Hướng phát triển → Lời cảm ơn.

## 17. Checklist trước khi submit
- Download về dạng PDF.
- Check format tạp chí/hội nghị (một cột hay hai cột).
- Check địa chỉ trường.
- Search dấu `?` và sửa lỗi render.
- Kiểm tra references (đúng, tồn tại, có DOI/URL, ưu tiên hội nghị/tạp chí).
- Check bảng (đặt gần đoạn mô tả, caption trên bảng).
- Check hình vẽ (đặt gần đoạn mô tả, không mờ, tự vẽ lại, label lớn, caption dưới hình).
- Không có dòng nào có 1 từ.
- Link GitHub phải access được, có README.

## 18. Template
- KLTN hướng nghiên cứu: https://www.overleaf.com/read/dkhtvqfkygsy#948246
- KLTN hướng hệ thống: https://www.overleaf.com/read/rgpnjfkpjjkq#4e9f17

## 19. Lưu ý chung
- Tất cả hình vẽ, thuật toán, bảng biểu đều có đoạn mô tả tương ứng ở trên hoặc dưới nơi đặt.
- Link cách vẽ flow chart: https://en.wikipedia.org/wiki/Flowchart
- Không dùng từ "tôi", "chúng tôi".
- Nếu viết quyển: viết theo các chương (sang chương mới chuyển trang).