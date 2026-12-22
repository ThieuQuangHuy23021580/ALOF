# ALOF Backend

> Dự án ALOF (Adaptive Learning Orchestration Framework) là một khung điều phối học tập thích ứng đa tín hiệu dành cho mô hình ngôn ngữ lớn. Thực trạng nghiên cứu cho thấy, các hệ thống gia sư AI hiện nay thường có xu hướng chỉ xử lý tương tác ngắn hạn và tập trung vào các khái niệm rời rạc thay vì nắm bắt trọn vẹn trạng thái học tập của người dùng. Nhằm vượt qua rào cản đó, ALOF đã được thiết kế và triển khai với bốn tầng chức năng chính bao gồm: (1) truy xuất bằng chứng học tập, (2) chẩn đoán mẫu lỗi theo thời gian, (3) lựa chọn chiến lược dạy và (4) sinh phản hồi.

Phần dưới đây trình bày bài toán, phương pháp, cấu trúc thư mục và cách chạy API của dự án.

## Bài toán

> Bài toán được đặt ra trong bối cảnh người học thực hiện một nhiệm vụ học tập mới dựa trên lịch sử tương tác dài hạn. Từ nhiệm vụ hiện tại cùng dữ liệu lịch sử này, hệ thống cần trích xuất một tập nhỏ các tương tác có giá trị chẩn đoán cao nhất, đáp ứng các ràng buộc về giới hạn số lượng lịch sử truy xuất (K tương tác) và ngân sách token. Các bằng chứng được truy xuất sẽ phục vụ việc xác định trạng thái học tập của người dùng thông qua diễn biến độ chính xác trên từng khái niệm kiến thức, từ đó phân loại lỗi theo các nhãn: ổn định, dai dẳng, đang hồi phục hoặc không ổn định.
>
> Dựa trên trạng thái được chẩn đoán, hệ thống sẽ tự động xác định hành động sư phạm phù hợp với người dùng. Và cuối cùng, Mô hình ngôn ngữ lớn sẽ tham gia chuyển đổi hành động sư phạm đó thành phản hồi bằng ngôn ngữ tự nhiên nhằm bảo đảm tính cá nhân hóa theo nhiệm vụ và trạng thái của người học.

### Đầu vào và đầu ra

> Về mặt hình thức, đầu vào của hệ thống gồm bốn thành phần diễn ra đồng thời. Thành phần thứ nhất là lịch sử tương tác H = {(qi,ai,ci,ti,ri)}n i=1, trong đó qi là câu hỏi, ai là đáp án của người học, ci ∈ {0,1} là nhãn đúng/sai, ti là dấu thời gian và ri là mức độ tự tin. Thành phần thứ hai là trạng thái hiện tại S của người học, mô tả tập khái niệm đã thành thạo, đang yếu và đang hồi phục. Thành phần thứ ba là tập khái niệm liên quan đến truy vấn hiện tại Cq ⊆ C , trong đó C là tập khái niệm đã chuẩn hoá và có cấu trúc đồ thị với các quan hệ prerequisite, related, similar và parent. Thành phần thứ tư là bản thân câu hỏi hiện tại q ở dạng văn bản tự nhiên tiếng Việt. Đầu ra của hệ thống cũng gồm bốn thành phần, lần lượt là: tập bằng chứng E gồm đúng K tương tác được hệ thống đánh giá là giàu chẩn đoán nhất; chẩn đoán D = (d1,d2,d3,d4) là bộ bốn nhãn mẫu lỗi cho khái niệm hiện tại; hành động dạy A ∈ {hint,remediate,review,advance,recover,challenge} được chọn theo chẩn đoán; và phản hồi R ở dạng ngôn ngữ tự nhiên do LLM sinh ra.

Biểu diễn đầu vào và đầu ra của dự án:

> Cho một nhiệm vụ học tập hiện tại q với tập khái niệm liên quan Cq ⊆ C , cùng với trạng thái người học S và lịch sử tương tác H, ALOF nhận đầu vào là bộ bốn (q,H,S,Cq) và tạo ra bộ bốn (E,D,A,R):
>
> E : tập bằng chứng lịch sử đã xếp hạng, |E| ≤ K và tổng token ≤ B;
>
> D : chẩn đoán tri thức có cấu trúc, gồm năm chỉ số thời gian và một nhãn mẫu lỗi;
>
> A : hành động dạy thích ứng thuộc một trong sáu kiểu định sẵn;
>
> R : phản hồi ngôn ngữ tự nhiên, là đầu ra duy nhất phụ thuộc mô hình sinh.
>
> Ba thành phần E, D, A là hàm xác định của (q,H,S,Cq). Thành phần R là hàm của ba thành phần kia cùng mô hình sinh.

### Ràng buộc thiết kế

> Hệ thống phải thoả mãn bốn ràng buộc nghiệp vụ quan trọng. Ràng buộc thứ nhất là ngân sách token: tập bằng chứng E phải có tổng số token không vượt quá 1200 token, vì nếu vượt thì phần prompt gửi cho LLM sẽ chiếm quá nhiều dung lượng cửa sổ ngữ cảnh và chi phí suy luận tăng tuyến tính theo số token. Ràng buộc thứ hai là tính xác định: với cùng đầu vào, hệ thống phải cho cùng đầu ra ở ba tầng xử lý quyết định, chỉ tầng sinh phản hồi mới được phép có tính ngẫu nhiên do bản chất của mô hình ngôn ngữ. Ràng buộc thứ ba là khả năng kiểm thử đơn vị: ba tầng quyết định phải là hàm thuần không phụ thuộc LLM, nên có thể viết unit test cho từng tầng mà không cần mock mô hình. Ràng buộc thứ tư là khả năng tái lập: tất cả siêu tham số phải được lưu trong một tệp cấu hình duy nhất để có thể tái lập thực nghiệm chỉ bằng một thao tác.

### Pipeline tổng quan

Sơ đồ pipeline của dự án:

![Pipeline bốn tầng của ALOF: truy xuất bằng chứng, chẩn đoán tri thức, chọn hành động dạy và sinh phản hồi](docs/kltn/images/alof-pipeline.png)

## Các thuật toán chính

### B.1 — Truy xuất bằng chứng

> Tầng B.1 đảm nhiệm việc lựa chọn các tương tác có giá trị chẩn đoán cao từ lịch sử H dựa trên tập khái niệm Cq. Đầu ra của tầng này là tập bằng chứng E, bao gồm tối đa K tương tác được lựa chọn trong giới hạn ngân sách token B. Đây là bước quan trọng nhằm đảm bảo quá trình chẩn đoán trạng thái học tập được thực hiện trên những bằng chứng phù hợp, thay vì sử dụng toàn bộ lịch sử tương tác một cách thiếu chọn lọc.

> ALOF kết hợp bốn tín hiệu đã được chuẩn hóa về miền [0,1] để đánh giá và xếp hạng các tương tác ứng viên theo công thức:
>
> score(hi) = wc · Sc + we · Se + wr · Sr + ws · Ss, (3.6)
>
> Trong đó, Sc biểu thị mức độ liên quan về khái niệm dựa trên giao giữa các tập định danh chuẩn; Se phản ánh kết quả đúng sai; Sr thể hiện mức độ gần về thời gian thông qua cơ chế suy giảm mũ; và Ss biểu thị mức độ tương đồng từ vựng. Các tín hiệu được kết hợp theo tỉ lệ trọng số xác định (wc,we,wr,ws) = (0,40, 0,25, 0,20, 0,15). Điểm đáng chú ý trong thiết kế này là việc ưu tiên mức độ liên quan về khái niệm thay vì phụ thuộc chủ yếu vào tương đồng ngữ nghĩa toàn cục, trong khi thông tin thời gian và kết quả đúng sai đóng vai trò bổ sung cho quá trình xếp hạng.

Quy trình truy xuất bằng chứng của dự án:

![Quy trình truy xuất bằng chứng Top-K của ALOF](docs/kltn/images/alof-evidence-retrieval.png)

### B.2 — Chẩn đoán tri thức theo thời gian

> Với mỗi khái niệm c ∈ Cq, hệ thống trước hết trích xuất tập quan sát Oc từ lịch sử H dựa trên định danh khái niệm. Tập quan sát này được sử dụng để xây dựng chuỗi kết quả đúng sai theo thời gian để làm cơ sở tính toán năm chỉ số chẩn đoán:
>
> 1. Áp lực lỗi gần đây Prec: phản ánh mức độ tập trung của các lỗi trong khoảng thời gian gần hiện tại. Các quan sát mới hơn nhận trọng số lớn hơn thông qua cơ chế suy giảm mũ, nhờ đó những sai sót gần đây có ảnh hưởng đáng kể hơn đến kết quả chẩn đoán.
> 2. Độ dai dẳng Spers: kết hợp tỷ lệ độ dài chuỗi lỗi dài nhất với áp lực lỗi gần đây Prec. Chỉ số này phản ánh đồng thời việc lỗi có kéo dài liên tục hay không và liệu tình trạng mắc lỗi vẫn còn diễn ra gần đây không.
> 3. Độ hồi phục Srec: đánh giá dấu hiệu cải thiện thông qua tỷ lệ chuyển từ sai sang đúng và độ dài chuỗi trả lời đúng gần nhất. Giá trị cao cho thấy người học có những biểu hiện tiến bộ sau các lần mắc lỗi thay vì chỉ dựa vào một câu trả lời đúng đơn lẻ.
> 4. Tỷ lệ đảo chuẩn hóa Sinst: đo tỷ lệ các cặp quan sát liên tiếp có sự thay đổi trạng thái đúng sai. Chỉ số đạt 1,00 đối với chuỗi xen kẽ hoàn toàn và bằng 0 đối với chuỗi không có sự đảo trạng thái nhằm phản ánh trực tiếp mức độ dao động kết quả học tập của người dùng.
> 5. Rủi ro mất khả năng nhớ Rret: ước lượng nguy cơ suy giảm khả năng ghi nhớ dựa trên đường cong suy giảm mũ Ebbinghaus.

> Sau khi tính các chỉ số, thuật toán sẽ gán nhãn theo thứ tự ưu tiên đã xác định. Trước hết, nếu Sinst ≥ 0,65 thì khái niệm được phân loại là unstable. Điều kiện này được xét đầu tiên nhằm ưu tiên nhận diện chuỗi có mức dao động cao kể cả khi chuỗi đó đồng thời có một số dấu hiệu của tình trạng mắc lỗi kéo dài. Nếu điều kiện trên không thỏa mãn thì nhãn persistent được gán khi cả Spers ≥ 0,60 và Prec ≥ 0,60, có nghĩa là lỗi vừa có tính dai dẳng vừa còn hiện diện đáng kể trong giai đoạn gần đây. Tiếp theo, nhãn recovering được gán khi Srec ≥ 0,55 và Srec > Spers thể hiện dấu hiệu hồi phục nổi trội hơn dấu hiệu dai dẳng. Những trường hợp còn lại được xếp vào stable.

### B.3 — Chọn hành động dạy

> Tầng B.3 tiếp nhận kết quả chẩn đoán (D), trạng thái người học (S) và tập khái niệm liên quan đến nhiệm vụ hiện tại (Cq) từ đó lựa chọn hành động dạy học (A) phù hợp với trạng thái hiện tại của người dùng. Hệ thống sử dụng sáu kiểu hành động được xác định trước gồm introduce, explain, scaffold, practice, review và exam. Thay vì để mô hình ngôn ngữ tự quyết định hành động từ đầu vào một cách tự do thì tầng này áp dụng một tập quy tắc xác định với thứ tự ưu tiên rõ ràng. Nhờ đó mà khi nhiều điều kiện cùng xuất hiện trong một lượt học, quyết định cuối cùng của hệ thống vẫn tuân theo một trình tự thống nhất thay vì phụ thuộc vào cách diễn giải ngẫu nhiên của mô hình.

> Sáu hành động thể hiện những mục tiêu sư phạm khác nhau. Introduce được sử dụng khi cần bắt đầu xây dựng kiến thức cho một khái niệm chưa có bằng chứng quan sát. Scaffold hướng đến việc hỗ trợ chi tiết từng bước, đặc biệt là khi người học chưa vận dụng được kiến thức nền tảng cần thiết. Explain tập trung giải thích lại nội dung còn yếu để cải thiện mức độ hiểu. Trong khi đó, practice tạo cơ hội củng cố kiến thức thông qua luyện tập có định hướng; exam hướng đến việc kiểm tra mức độ làm chủ hoặc đặt ra thử thách cao hơn; còn review được sử dụng để ôn tập khi không có điều kiện ưu tiên nào khác được đáp ứng.

### B.4 — Sinh phản hồi

> Tầng B.4 nhận đầu vào là (q,E,D,A) và trả về phản hồi R ở dạng ngôn ngữ tự nhiên tiếng Việt. Đây là tầng duy nhất có tính ngẫu nhiên bởi vì tất cả quyết định thích ứng đã được chốt bởi ba tầng trước nên ở bước này LLM chỉ thực thi nhiệm vụ diễn đạt câu trả lời. Chỉ dẫn gửi cho mô hình được dựng theo cấu trúc bốn thành phần [17] bao gồm (1)chỉ thị vai trò gia sư, (2) ngữ cảnh kèm theo bằng chứng và chẩn đoán, (3) ràng buộc, và (4) định dạng đầu ra. Ba ràng buộc bắt buộc là: (i) không trả lời thẳng đáp án, (ii) ưu tiên tiếng Việt, và (iii) phù hợp với hành động dạy đã chọn. Tham số nhiệt độ lấy mẫu (sampling temperature) mặc định được đặt là 0,3 thay vì 0 để giữ một mức độ tự nhiên nhất định trong diễn đạt và tính ổn định của quyết định được bảo đảm bởi ba tầng xác định ở trên.

## Kết quả đánh giá của dự án

> Chuẩn đối sánh ALOF gồm 400 kịch bản tiếng Việt được chia thành tám tập với 50 kịch bản mỗi tập và bao quát ba nhóm tình huống đánh giá chính: ngữ cảnh dài (lịch sử hàng trăm tương tác), đa khái niệm (nhiều khái niệm trong cùng nhiệm vụ), và chiến lược dạy (nhiều mẫu lỗi theo thời gian).

> Kết quả truy xuất của dự án cho thấy ALOF đạt F1 = 0,8161 trên tập dữ liệu tham chiếu chuẩn. Đây cũng chính là mức cao nhất về mặt lý thuyết khi hệ thống chỉ được phép lựa chọn tối đa K = 5 bằng chứng.

## Cấu trúc backend

```text
backend/
├── application/
│   ├── composition/       # Lắp ghép các thành phần ứng dụng
│   ├── learning/          # Luồng xử lý nghiệp vụ học tập
│   ├── orchestration/     # Điều phối yêu cầu và workflow
│   ├── planning/          # Lập kế hoạch thực thi
│   ├── retrieval/         # Truy xuất bằng chứng
│   ├── routing/           # Nhận diện ý định và định tuyến
│   ├── runtime/           # Thực thi workflow
│   └── services/          # Dịch vụ ứng dụng
├── components/            # Các component gia sư và học tập
├── config/                # Cấu hình ứng dụng và mô hình
├── core/                  # Registry, context, executor và kết quả
├── db/                    # Cơ sở dữ liệu và tích hợp lưu trữ
├── domain/                # Mô hình người học, tri thức và workflow
├── infrastructure/
│   ├── knowledge/          # Lưu trữ và truy vấn tri thức
│   ├── learning/           # Lưu trữ trạng thái học tập
│   ├── prompts/            # Prompt và dựng ngữ cảnh
│   └── providers/          # Kết nối các LLM provider
├── benchmark/              # Bộ benchmark và công cụ đánh giá
├── tests/                  # Kiểm thử backend
└── main.py                 # Điểm vào API
```

## Yêu cầu

- Python 3.10 trở lên.
- API key của LLM provider được cấu hình trong `.env` nếu sử dụng chức năng sinh phản hồi.

## Cài đặt và chạy API

Từ thư mục gốc của repo, tạo môi trường và cài các thư viện backend:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Khởi động API từ thư mục gốc:

```powershell
python -m uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

Khi server hoạt động, tài liệu OpenAPI mặc định có tại [http://localhost:8000/docs](http://localhost:8000/docs).

## Công nghệ

- **API và backend:** Python, FastAPI, Pydantic.
- **Lưu trữ:** SQLAlchemy, Alembic và SQLite theo cấu hình mẫu.
- **Mô hình ngôn ngữ:** Gemini và các provider tương thích OpenAI, cấu hình qua biến môi trường.
