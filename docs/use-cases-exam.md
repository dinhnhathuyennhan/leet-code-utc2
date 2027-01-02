# Đặc tả Use-case

## Module: Bài kiểm tra (Exam)

Exam là bài kiểm tra có giám sát thuộc một Course. Teacher chủ Course tạo Exam, chọn bài và đặt thời lượng, khung giờ mở đề, số lượt làm. Student làm bài ở chế độ toàn màn hình, có đồng hồ do server giữ. Thoát toàn màn hình, chuyển tab, đóng hoặc tải lại trang, hay hết giờ đều khiến bài bị nộp. API chi tiết ở `api-design-exam.md`. Sơ đồ tuần tự của một lượt làm bài ở `diagrams/sequence/sequence-exam-attempt.puml`.

### Use-case: Tạo và cấu hình bài kiểm tra

| | |
|---|---|
| **Description** | Teacher chủ Course tạo Exam với tiêu đề, mô tả, thời lượng (phút), khung giờ mở `open_at`–`close_at` và số lượt tối đa |
| **Trigger** | Teacher mở tab "Bài kiểm tra" của lớp và bấm "Tạo bài kiểm tra" |
| **Pre-condition** | Đã đăng nhập với vai trò Teacher và là chủ Course |
| **Post-condition** | Exam mới được tạo, chưa có bài |
| **Basic flow** | 1. Teacher nhập thông tin và lưu<br>2. Hệ thống kiểm tra quyền và dữ liệu (tiêu đề không rỗng, thời lượng 1–600 phút, `open_at` trước `close_at`, thời lượng không dài hơn khung giờ, số lượt 1–20)<br>3. Hệ thống tạo Exam và trả thông tin |
| **Alternative flow** | **A1. Sửa Exam**: Teacher đổi thông tin. Hệ thống đồng bộ khung giờ các bài trong đề. Thay đổi chỉ áp dụng cho lượt bắt đầu sau đó |
| **Exception flow** | **E1. Không phải chủ Course (kể cả Admin)**: trả lỗi 403<br>**E2. Dữ liệu không hợp lệ**: trả lỗi 422<br>**E3. Giảm số lượt tối đa xuống thấp hơn số lượt một SV đã làm**: trả lỗi 409 |

### Use-case: Chọn bài cho bài kiểm tra

| | |
|---|---|
| **Description** | Teacher thêm bài vào Exam từ ngân hàng đề hoặc tạo bài mới ngay trong Exam, và gỡ bài khỏi Exam |
| **Trigger** | Teacher mở trang chi tiết Exam, bấm "Thêm từ ngân hàng đề", "Tạo bài mới" hoặc nút xoá một bài |
| **Pre-condition** | Teacher là chủ Course; Exam chưa có lượt làm bài nào |
| **Post-condition** | Exam có bản sao riêng của bài (kèm testcase), hoặc bài bị gỡ khỏi Exam |
| **Basic flow** | 1. Teacher chọn bài trong ngân hàng đề hoặc nhập bài mới<br>2. Hệ thống kiểm tra quyền sao chép bài nguồn<br>3. Hệ thống tạo bản sao với `exam_id` là Exam đích và khung giờ theo Exam. Bài nguồn giữ nguyên<br>4. Bài của Exam không xuất hiện trong ngân hàng đề |
| **Exception flow** | **E1. Exam đã có lượt làm bài**: trả lỗi 409, không đổi đề<br>**E2. Không có quyền với bài nguồn**: trả lỗi 403<br>**E3. Bài không tồn tại**: trả lỗi 404 |

Bài trong Exam không sửa được. Muốn đổi thì gỡ rồi thêm lại trước khi có SV làm bài.

### Use-case: Làm bài kiểm tra

| | |
|---|---|
| **Description** | Student bắt đầu một lượt, làm bài ở chế độ toàn màn hình trong thời gian cho phép, chạy thử với test mẫu, nộp riêng từng bài để biết số test đạt, rồi kết thúc lượt |
| **Trigger** | Student bấm "Bắt đầu làm bài" và đồng ý với luật thi trong hộp thoại xác nhận |
| **Pre-condition** | Student đang ghi danh trong Course; Exam đang mở, có bài; Student còn lượt; trình duyệt hỗ trợ toàn màn hình |
| **Post-condition** | Lượt chuyển sang `submitted` kèm `end_reason`; mỗi bài có code tạo một Submission và được chấm nền |
| **Basic flow** | 1. Student đọc luật thi và bấm xác nhận. Nếu đề sắp đóng, không đủ trọn thời lượng thì trang báo số phút thực còn lại<br>2. Frontend bật toàn màn hình ngay trong sự kiện click (trình duyệt bắt buộc)<br>3. Frontend gọi API bắt đầu lượt. Hệ thống kiểm tra khung giờ và số lượt, tạo lượt với `deadline_at = min(bắt đầu + thời lượng, close_at)`, rồi trả đề (không hint, chỉ test mẫu) và giờ server<br>4. Frontend hiển thị đề, editor và đồng hồ đếm ngược theo giờ server. Còn 5 phút và 1 phút thì cảnh báo<br>5. Student viết code và chạy thử với test mẫu. Dán, kéo thả và chuột phải trong editor bị chặn. Frontend tự lưu nháp khoảng 15 giây một lần<br>6. Student có thể bấm "Nộp bài này" để chấm riêng một bài với mọi test, nhiều lần, mỗi bài cách nhau ít nhất 30 giây; lượt vẫn tiếp tục<br>7. Student bấm "Kết thúc bài thi" và xác nhận<br>8. Hệ thống lưu code cuối, chốt lượt với `manual`, tạo Submission cho các bài có code chưa nộp riêng và đưa vào hàng đợi chấm<br>9. Frontend thoát toàn màn hình, quay về trang Exam và hiển thị điểm, số test đúng khi chấm xong |
| **Alternative flow** | **A1. Thoát toàn màn hình** (Esc, F11…): Frontend hiện hộp thoại "Bạn có chắc muốn thoát?" đếm ngược 10 giây với nút [Quay lại làm bài] và [Thoát và nộp bài]. Quay lại thì làm tiếp. Bấm nộp hoặc hết 10 giây thì nộp với `fullscreen_exit`<br>**A2. Chuyển tab / thu nhỏ cửa sổ**: nộp ngay với `tab_hidden`. Chuyển sang cửa sổ khác mà trang thi vẫn hiển thị (màn hình thứ hai): cảnh báo đếm ngược 5 giây, không quay lại thì nộp với `window_blur`<br>**A3. Đóng hoặc tải lại trang**: trình duyệt hỏi xác nhận rời trang. Frontend gửi request nộp `page_leave` bằng `fetch keepalive`. Nếu request không tới được server, lần sau mở trang Exam hệ thống nộp lượt dở đó với `page_leave` bằng bản nháp<br>Bấm Back của trình duyệt: Frontend giữ ở phòng thi và hỏi xác nhận nộp bài<br>**A4. Hết giờ**: đồng hồ về 0 thì Frontend nộp với `timeout`<br>**A5. Trình duyệt sập / mất mạng**: quá `deadline_at` 30 giây mà chưa nộp thì server tự chốt lượt bằng bản nháp cuối với `server_expired` |
| **Exception flow** | **E1. Trình duyệt không hỗ trợ hoặc từ chối toàn màn hình**: báo lỗi, không tạo lượt<br>**E2. Exam chưa mở/đã đóng, chưa có bài, hết lượt**: trả lỗi 409, Frontend thoát toàn màn hình và báo lỗi<br>**E3. Lưu nháp/chạy thử khi lượt đã kết thúc hoặc hết giờ**: trả lỗi 409<br>**E4. Nộp bài lỗi do mạng/server**: giữ phòng thi và code, tự nộp lại mỗi 5 giây<br>**E5. Nộp lại lượt đã nộp**: trả 200 cùng kết quả hiện tại, không tạo thêm Submission<br>**E6. Nộp riêng một bài khi lần trước đang chấm hoặc chưa đủ 30 giây**: trả lỗi 409/429, lượt vẫn tiếp tục |

Bài nộp của Exam không dùng được AI review. Mỗi bài lấy điểm cao nhất trong các lần nộp của lượt (điểm GV sửa tay được ưu tiên). Điểm lượt là trung bình điểm các bài (bài không nộp tính 0). Điểm Exam là lượt cao nhất.

### Use-case: Theo dõi lượt làm bài và cấp thêm lượt

| | |
|---|---|
| **Description** | Teacher xem từng SV đã làm bao nhiêu lượt, lý do kết thúc mỗi lượt, điểm, code đã nộp, và cấp thêm lượt cho SV |
| **Trigger** | Teacher mở trang chi tiết Exam (Admin chỉ xem) |
| **Pre-condition** | Teacher là chủ Course, hoặc người dùng là Admin (chỉ xem) |
| **Post-condition** | Không đổi dữ liệu; riêng khi cấp thêm lượt thì `extra_attempts` của SV tăng đúng số lượt đã nhập |
| **Basic flow** | 1. Hệ thống chốt các lượt đã quá hạn<br>2. Hệ thống trả danh sách SV đang ghi danh kèm các lượt (giờ bắt đầu/nộp, lý do, điểm) và điểm cao nhất. Lý do vi phạm (`fullscreen_exit`, `tab_hidden`, `window_blur`, `page_leave`) được tô đỏ<br>3. Teacher chọn một lượt để xem code và kết quả từng bài, gồm mọi lần nộp và lần nào được tính điểm<br>4. Teacher nhập số lượt cấp thêm cho một SV. Hộp thoại hiện số lượt đã dùng, tổng hiện tại và tổng sau khi cấp; số nhập vào được cộng dồn vào tổng<br>5. Với một bài đã nộp, Teacher sửa điểm, nhận xét; bài lỗi hệ thống chấm thì chấm lại |
| **Exception flow** | **E1. Không có quyền**: trả lỗi 403<br>**E2. SV không thuộc Course**: trả lỗi 404<br>**E3. Admin cấp thêm lượt**: trả lỗi 403<br>**E4. Số lượt trống, không phải số nguyên hoặc ngoài 1–20**: báo lỗi, không gửi request |

### Use-case: Tính điểm bài kiểm tra vào điểm tổng

| | |
|---|---|
| **Description** | Teacher đặt trọng số bài kiểm tra `exam_weight_percent` (0–100) trong phần sửa thông tin lớp. Bảng điểm và file xlsx hiển thị cột từng bài kiểm tra và cột tổng |
| **Trigger** | Teacher sửa lớp học hoặc mở bảng điểm |
| **Pre-condition** | Teacher là chủ Course |
| **Post-condition** | Điểm tổng được tính lại theo trọng số mới |
| **Basic flow** | 1. Teacher nhập trọng số và lưu<br>2. Hệ thống tính điểm tổng = `(1 - w) × TB các buổi + w × TB các bài kiểm tra`. Bài kiểm tra SV chưa làm tính 0. Chỉ tính các Exam đã có bài<br>3. Bảng điểm hiển thị cột điểm từng Exam, cột "Kiểm tra: tổng" và điểm tổng mới |
| **Alternative flow** | **A1. Trọng số 0 hoặc lớp chưa có Exam nào có bài**: điểm tổng giữ công thức cũ (TB các buổi)<br>**A2. Trọng số lớn hơn 0 nhưng lớp không có buổi nào có bài**: điểm tổng là TB các bài kiểm tra |
| **Exception flow** | **E1. Trọng số ngoài 0–100**: trả lỗi 422 |
