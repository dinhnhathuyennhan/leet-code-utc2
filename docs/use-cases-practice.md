# Đặc tả Use-case

## Module: Khu luyện tập (Practice)

Chi tiết API, luật tiến độ và luật lửa: [api-design-practice.md](api-design-practice.md).

### Use-case: Xem bài hôm nay và lửa

| | |
|---|---|
| **Description** | Sinh viên xem bài được giao trong ngày, chuỗi lửa, kỷ lục, lượt đóng băng còn lại và lịch 30 ngày |
| **Trigger** | Sinh viên mở trang có khung bài hôm nay |
| **Pre-condition** | Đã đăng nhập bằng tài khoản Sinh viên |
| **Post-condition** | Tiến độ còn thiếu được bù; Sinh viên có tối đa một bài cho ngày hôm nay |
| **Basic flow** | 1. Hệ thống bù bài đã giải, ngày có lửa và chặng<br>2. Nếu hôm nay chưa giao bài, hệ thống chọn một bài: ở chặng đang học, rồi các chặng đã mở, rồi ngân hàng đề, cuối cùng là bài ôn lại<br>&nbsp;&nbsp;&nbsp;2a. Nếu không còn bài nào để giao, hệ thống chỉ hiển thị lửa<br>3. Hệ thống tính chuỗi, tự dùng lượt đóng băng cho ngày bị lỡ, và trả về cùng bài hôm nay<br>&nbsp;&nbsp;&nbsp;3a. Nếu hôm nay hoặc hôm qua còn bài đang chờ kết quả, hệ thống báo đang chờ và không tính ngày đó là lỡ |
| **Exception flow** | **E1. Bài hôm nay bị xoá, hoặc bị tắt hay mất testcase khi chưa làm xong**: hệ thống giao bài khác nếu còn; đang chờ chấm bài nộp hôm nay thì giữ bài<br>**E1b. Bài hoá ra đã giải từ hôm trước** (nộp trước nửa đêm, chấm xong sau): hệ thống giao bài khác nếu còn<br>**E2. Hai lần mở đầu tiên cùng lúc** (ví dụ hai tab): cả hai nhận cùng một bài |

### Use-case: Giữ lửa

| | |
|---|---|
| **Description** | Sinh viên làm đúng một bài mới hoặc bài ôn được giao để thắp lửa trong ngày |
| **Trigger** | Một bài nộp luyện tập hoặc trên lớp được chấm đúng toàn bộ testcase |
| **Pre-condition** | Bài chưa từng được giải, hoặc là bài ôn giao hôm đó hay hôm trước, nộp ở khu luyện tập |
| **Post-condition** | Ngày nộp (giờ Việt Nam) có lửa; nếu giải ở khu luyện tập thì màn nhóm lửa hiện ra. Màu lửa theo độ dài chuỗi: cam, từ 7 ngày xanh dương, từ 30 ngày tím, từ 100 ngày lục bảo; đúng ngày chạm mốc thì có cảnh lửa tiến hoá |
| **Basic flow** | 1. Hệ thống lưu kết quả chấm<br>2. Hệ thống ghi ngày có lửa theo giờ nộp<br>3. Lần xem bài hôm nay tiếp theo, chuỗi được tính lại |
| **Exception flow** | **E1. Ghi nhận lỗi**: kết quả chấm vẫn được lưu; ngày lửa được bù ở lần mở sau<br>**E2. Kết quả về trễ** (ví dụ chấm lại bài cũ): ngày được cộng theo giờ nộp, không làm chuỗi hiện tại ngắn đi |

### Use-case: Xem lộ trình luyện tập

| | |
|---|---|
| **Description** | Sinh viên xem các chặng luyện tập, chặng nào đã qua, đang mở hoặc còn khoá, và số bài đã giải |
| **Trigger** | Sinh viên mở khu luyện tập |
| **Pre-condition** | Đã đăng nhập bằng tài khoản Sinh viên |
| **Post-condition** | Tiến độ còn thiếu được bù: bài đã giải và ngày có lửa chưa ghi nhận, chặng đủ điều kiện mở hoặc qua |
| **Basic flow** | 1. Hệ thống bù tiến độ từ các bài nộp đúng của Sinh viên, gồm cả bài trên lớp là bản sao của bài ngân hàng<br>2. Hệ thống xét lại từng chặng đang công bố theo thứ tự: chặng đầu luôn mở, chặng sau mở khi đã qua chặng liền trước<br>3. Hệ thống trả về các chặng kèm trạng thái, tiến độ và chặng hiện tại<br>&nbsp;&nbsp;&nbsp;3a. Nếu chưa có chặng nào được công bố, danh sách rỗng |
| **Exception flow** | **E1. Mất kết nối/lỗi hệ thống**: hệ thống hiển thị thông báo lỗi, use-case kết thúc |

### Use-case: Học một chặng

| | |
|---|---|
| **Description** | Sinh viên đọc bài lý thuyết và xem danh sách bài của một chặng đã mở |
| **Trigger** | Sinh viên chọn một chặng trong lộ trình |
| **Pre-condition** | Đã đăng nhập bằng tài khoản Sinh viên |
| **Post-condition** | Như "Xem lộ trình luyện tập" |
| **Basic flow** | 1. Hệ thống bù tiến độ rồi kiểm tra chặng<br>&nbsp;&nbsp;&nbsp;1a. Nếu chặng không tồn tại hoặc là bản nháp, hệ thống báo không tìm thấy, use-case kết thúc<br>&nbsp;&nbsp;&nbsp;1b. Nếu chặng còn khoá, hệ thống báo "Bạn cần qua chặng trước để mở chặng này", use-case kết thúc<br>2. Hệ thống trả về bài đọc và danh sách bài theo ba phần Luyện tay, Vận dụng, Thử thách, đánh dấu bài đã giải |
| **Exception flow** | **E1. Admin gỡ chặng trong lúc Sinh viên đang xem**: lần tải sau báo không tìm thấy chặng; tiến độ ở chặng này vẫn giữ và hiện lại khi chặng được công bố lại |

### Use-case: Làm và nộp bài luyện tập

| | |
|---|---|
| **Description** | Sinh viên chạy thử, nộp bài và nhận kết quả chấm. Kết quả không ảnh hưởng điểm môn học |
| **Trigger** | Sinh viên chọn bài hôm nay hoặc một bài trong chặng |
| **Pre-condition** | Bài thuộc ngân hàng đề, và nằm trong chặng đã mở với Sinh viên, hoặc Sinh viên đã từng nộp bài này, hoặc là bài hôm nay (giao hôm nay hay hôm qua, còn bật luyện tập) |
| **Post-condition** | Có một bài nộp luyện tập. Nếu đúng toàn bộ testcase thì bài được tính là đã giải, và chặng có thể được qua |
| **Basic flow** | 1. Hệ thống hiển thị đề và testcase mẫu; độ phức tạp chỉ hiện sau khi đã giải<br>2. Sinh viên viết code, có thể chạy thử với testcase mẫu nhiều lần (không tạo bài nộp)<br>3. Sinh viên nộp bài<br>4. Hệ thống kiểm tra điều kiện nộp<br>&nbsp;&nbsp;&nbsp;4a. Nếu bài đang tắt luyện tập hoặc chưa có testcase, hệ thống từ chối, use-case kết thúc<br>&nbsp;&nbsp;&nbsp;4b. Nếu Sinh viên có bài luyện tập khác vừa nộp đang chấm, hệ thống yêu cầu đợi kết quả, use-case tiếp tục ở bước 2<br>5. Hệ thống tạo bài nộp và đưa vào hàng đợi chấm của khu luyện tập<br>6. Hệ thống chấm và lưu kết quả<br>&nbsp;&nbsp;&nbsp;6a. Nếu chưa đúng hết testcase, Sinh viên xem kết quả, use-case tiếp tục ở bước 2<br>7. Hệ thống ghi nhận bài đã giải, ngày có lửa và xét lại các chặng |
| **Exception flow** | **E1. Máy chấm lỗi**: hệ thống tự thử lại; quá thời hạn chờ thì bài nộp chuyển sang "lỗi hệ thống", Sinh viên dùng "Chấm lại bài lỗi hệ thống"<br>**E2. Ghi nhận tiến độ lỗi ở bước 7**: kết quả chấm vẫn được lưu; tiến độ được bù ở lần mở bài hôm nay, lộ trình, chặng hoặc đề bài tiếp theo<br>**E3. Hai yêu cầu nộp cùng lúc** (ví dụ hai tab): chỉ một yêu cầu thành công, yêu cầu kia nhận thông báo ở bước 4b |

### Use-case: Được tính bài đã giải trên lớp

| | |
|---|---|
| **Description** | Sinh viên giải bài trên lớp được sao chép từ ngân hàng đề thì lộ trình cũng tính là đã giải |
| **Trigger** | Bài nộp trên lớp được chấm đúng toàn bộ testcase |
| **Pre-condition** | Bài trên lớp còn liên kết với bài ngân hàng, tức là chưa bên nào đổi chữ ký hàm và Giáo viên chưa đổi nội dung testcase của bản sao |
| **Post-condition** | Bài ngân hàng tương ứng được tính là đã giải. Điểm trên lớp giữ nguyên |
| **Basic flow** | 1. Hệ thống lưu kết quả chấm của bài trên lớp như bình thường<br>2. Hệ thống ghi nhận đã giải cho bài ngân hàng nguồn, theo giờ nộp sớm nhất<br>3. Nếu là bài chưa từng giải, ngày nộp có lửa<br>4. Hệ thống xét lại các chặng của Sinh viên |
| **Exception flow** | **E1. Bản sao đã mất liên kết**: chỉ bản sao được ghi nhận, lộ trình không thay đổi |

### Use-case: Xem lịch sử và chấm lại bài lỗi hệ thống

| | |
|---|---|
| **Description** | Sinh viên xem các bài luyện tập mình đã nộp, và tự yêu cầu chấm lại bài bị lỗi hệ thống |
| **Trigger** | Sinh viên mở lịch sử nộp bài luyện tập |
| **Pre-condition** | Đã đăng nhập bằng tài khoản Sinh viên |
| **Post-condition** | Xem: không đổi dữ liệu. Chấm lại: bài nộp vào lại hàng đợi, giờ nộp giữ nguyên |
| **Basic flow** | 1. Hệ thống hiển thị danh sách bài nộp luyện tập của chính Sinh viên, mới nhất trước<br>2. Sinh viên chọn một bài nộp để xem code và kết quả<br>&nbsp;&nbsp;&nbsp;2a. Nếu testcase của đề đã đổi sau khi chấm, hệ thống chỉ cho biết tổng số testcase đạt<br>3. Với bài ở trạng thái "lỗi hệ thống", Sinh viên chọn "Chấm lại"<br>&nbsp;&nbsp;&nbsp;3a. Nếu Sinh viên đang có bài luyện tập khác được chấm, hệ thống yêu cầu đợi, use-case kết thúc<br>4. Hệ thống đưa bài vào hàng đợi chấm |
| **Exception flow** | **E1. Bài nộp của người khác hoặc bài nộp trên lớp**: hệ thống báo không tìm thấy, không tiết lộ bài có tồn tại |

### Use-case: Quản lý chặng của lộ trình

| | |
|---|---|
| **Description** | Admin tạo, sửa, sắp xếp, chọn bài và xoá chặng |
| **Trigger** | Admin mở trang quản lý lộ trình |
| **Pre-condition** | Đã đăng nhập bằng tài khoản Admin |
| **Post-condition** | Lộ trình được cập nhật. Chặng Sinh viên đã mở hoặc đã qua không bị khoá lại |
| **Basic flow** | 1. Hệ thống hiển thị mọi chặng (cả nháp) và điều kiện công bố còn thiếu của từng chặng<br>2. Admin tạo chặng mới; chặng ở trạng thái nháp và nằm cuối lộ trình<br>3. Admin nhập mô tả, bài đọc tiếng Việt và tiếng Anh<br>4. Admin chọn bài từ ngân hàng đề, xếp vào ba phần và lưu cả danh sách<br>&nbsp;&nbsp;&nbsp;4a. Nếu có bài đã thuộc chặng khác, hệ thống báo tên bài và chặng, danh sách cũ giữ nguyên, use-case tiếp tục ở bước 4<br>5. Admin đổi thứ tự các chặng khi cần<br>6. Admin xoá chặng không dùng<br>&nbsp;&nbsp;&nbsp;6a. Nếu chặng đang công bố hoặc đã có Sinh viên mở, hệ thống từ chối |
| **Exception flow** | **E1. Sửa chặng đang công bố làm thiếu bài, thiếu bài đọc, hoặc thêm bài đang tắt luyện tập**: hệ thống từ chối và kể các điều kiện thiếu, dữ liệu giữ nguyên<br>**E2. Hai Admin sửa cùng lúc**: hệ thống xử lý lần lượt; nếu danh sách chặng đã thay đổi thì lệnh đổi thứ tự cũ bị từ chối |

### Use-case: Công bố và gỡ chặng

| | |
|---|---|
| **Description** | Admin công bố chặng để Sinh viên thấy, hoặc gỡ về nháp |
| **Trigger** | Admin nhấn "Công bố" hoặc "Gỡ" ở một chặng |
| **Pre-condition** | Đã đăng nhập bằng tài khoản Admin; chặng tồn tại |
| **Post-condition** | Trạng thái chặng thay đổi; tiến độ của Sinh viên được giữ lại |
| **Basic flow** | 1. Admin chọn công bố<br>2. Hệ thống kiểm tra: ít nhất 3 bài Luyện tay, 3 bài Vận dụng, bài đọc hai ngôn ngữ, mọi bài bật luyện tập và có testcase<br>&nbsp;&nbsp;&nbsp;2a. Nếu thiếu, hệ thống kể đủ các điều kiện thiếu, use-case kết thúc<br>3. Hệ thống công bố chặng; Sinh viên đủ điều kiện thấy chặng mở ở lần mở lộ trình tiếp theo |
| **Exception flow** | **E1. Bài của chặng bị tắt hoặc sửa đúng lúc công bố**: hệ thống chờ thao tác kia xong rồi mới kiểm tra ở bước 2 |

### Use-case: Tắt luyện tập một bài

| | |
|---|---|
| **Description** | Admin tắt luyện tập một bài ngân hàng cần giữ kín (ví dụ để làm bài kiểm tra) |
| **Trigger** | Admin tắt luyện tập khi sửa bài ngân hàng |
| **Pre-condition** | Đã đăng nhập bằng tài khoản Admin |
| **Post-condition** | Sinh viên không chạy thử và nộp được bài này ở khu luyện tập. Ai từng nộp vẫn xem được đề |
| **Basic flow** | 1. Admin tắt luyện tập và lưu<br>2. Hệ thống kiểm tra bài có nằm trong chặng đang công bố không<br>&nbsp;&nbsp;&nbsp;2a. Nếu có, hệ thống từ chối, use-case kết thúc<br>3. Hệ thống lưu thay đổi |
| **Exception flow** | **E1. Admin khác thêm bài vào chặng đang công bố cùng lúc**: thao tác đến sau bị từ chối; chặng công bố không chứa bài đã tắt |

### Use-case: Sửa testcase sai và chấm lại

| | |
|---|---|
| **Description** | Admin sửa testcase sai của bài ngân hàng đã có người nộp, rồi chấm lại cho những người bị chấm sai |
| **Trigger** | Admin phát hiện testcase sai |
| **Pre-condition** | Đã đăng nhập bằng tài khoản Admin |
| **Post-condition** | Testcase được sửa; bài nộp chưa đạt của Sinh viên chưa giải được chấm lại; ai đã giải vẫn được tính |
| **Basic flow** | 1. Admin sửa testcase<br>&nbsp;&nbsp;&nbsp;1a. Nếu bài còn bài nộp đang chấm, hệ thống từ chối, Admin thử lại sau khi chấm xong<br>2. Kết quả từng testcase của các bài nộp cũ được ẩn, chỉ còn tổng số đạt<br>3. Admin chọn "Chấm lại"<br>4. Hệ thống đưa các bài nộp chưa đạt vào hàng đợi luyện tập và báo số lượng<br>5. Sinh viên có bài đúng sau khi chấm lại được ghi nhận tiến độ theo giờ nộp ban đầu |
| **Exception flow** | **E1. Đợt chấm lại lớn**: bài mới nộp phải chờ và Admin chưa sửa tiếp được testcase tới khi chấm xong; xem mục "Vận hành" trong api-design-practice.md<br>**E2. Bài nộp kẹt ở trạng thái đang chấm**: bước 1a lặp lại cho tới khi backend khởi động lại |
