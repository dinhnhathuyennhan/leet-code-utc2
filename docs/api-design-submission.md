# Thiết kế API — Bài nộp (Submission)

## Quy ước

- Submission hiện tham chiếu trực tiếp Problem, Student và testcase của Problem.
- Bài nộp ở khu luyện tập là Submission của Problem bank (`lesson_id = null`): sinh viên nộp, xem và chấm lại qua `/practice/*` ([api-design-practice.md](api-design-practice.md)), không tính vào điểm lớp.
- Các màn hình Teacher hiện truy vấn Submission qua Problem → Lesson → Course; vì vậy Problem bank (`lesson_id = null`) không thuộc phạm vi các danh sách/chi tiết Submission này. Khi thêm bài bank vào Lesson, hệ thống tạo Problem bản sao với `problem_id` riêng; Submission cũ không được sao chép.
- Router này chỉ cung cấp chức năng quản lý bài nộp cho Teacher chủ Course (`require_role(Role.TEACHER)`): danh sách bài cần xử lý, chi tiết, ghi feedback/điểm tay, chấm lại.
- Teacher chỉ xem và xử lý bài thuộc Course mình tạo. **Admin không quản lý bài nộp**: gọi các endpoint `/submissions/pending`, `/submissions/{submission_id}` (GET, PATCH) và `/submissions/{submission_id}/regrade` nhận 403.
- Sinh viên nộp bài qua `POST /courses/{course_id}/lessons/{lesson_id}/problems/{problem_id}/submissions` (xem api-design-problem.md); bài được chấm bất đồng bộ qua Judge0.
- **Bài nộp của bài kiểm tra**: Submission có thêm cột `exam_attempt_id` (FK tới `exam_attempt`, null với bài nộp thường). Server tạo các bài nộp này khi chốt một lượt làm bài kiểm tra (xem `api-design-exam.md`), mỗi bài có code một Submission, rồi chấm bằng cùng hàng đợi Judge0. Problem của bài kiểm tra không thuộc Lesson nên các danh sách bài nộp ở tài liệu này không gồm bài nộp của bài kiểm tra. Ba endpoint theo id (`GET`, `PATCH /submissions/{submission_id}` và `POST .../regrade`) thì nhận cả bài nộp của bài kiểm tra, kiểm tra quyền qua Exam → Course; `session_label` khi đó là "Bài kiểm tra: {tên}". Teacher xem code và kết quả qua `GET /courses/{course_id}/exams/{exam_id}/attempts/{attempt_id}`. Bài nộp của bài kiểm tra không dùng được AI review (403). Trong chi tiết lượt làm, Teacher có nút chấm lại (bài `internal_error`) và sửa điểm, nhận xét.

## GET /submissions/pending — Danh sách bài cần xử lý

**Query parameters**

| Field | Kiểu | Bắt buộc | Mặc định | Ghi chú |
|---|---|---|---|---|
| filter | string | không | `all` | Xem bảng giá trị `filter` bên dưới |
| search | string \| null | không | null | Tìm (không phân biệt hoa thường) theo MSSV, tên Sinh viên, mã/tên Course, report hoặc tên Problem |
| limit | int | không | 100 | Từ 1 đến 500 |
| course | string \| null | không | null | Chỉ lấy bài nộp thuộc `course_id` này |
| lesson_id | int \| null | không | null | Chỉ lấy bài nộp thuộc buổi học này |
| problem_id | int \| null | không | null | Chỉ lấy bài nộp của bài tập này |
| include_graded | bool | không | `false` | `true` thì lấy thêm bài `accepted` |

Danh sách gồm Submission status `pending`, `processing`, `wrong_answer`, `compile_error`, `time_limit_exceeded`, `runtime_error`, `internal_error` (thêm `accepted` khi `include_graded=true`), mới nộp xếp trước, đã giới hạn theo quyền người gọi.

Mỗi bài có `judge_kind` gom status thành 4 nhóm: `accepted`, `pending`, `compile_error`, còn lại (`processing`, `wrong_answer`, `time_limit_exceeded`, `runtime_error`, `internal_error`) là `wrong_answer`.

| `filter` | Lọc |
|---|---|
| `all` (hoặc giá trị lạ) | Không lọc |
| `pending`, `wrong_answer`, `compile_error`, `accepted` | Theo `judge_kind` |
| `graded` | status `accepted` |
| `error` | status `compile_error` |
| `needs_grading` | Chưa có `manual_score` và `judge_kind` khác `accepted` |

**Response 200 OK**: `PendingSubmissionListResponse` gồm `items`, `total`, `counts`. `counts` được tính sau khi giới hạn theo quyền, các query `course`/`lesson_id`/`problem_id` và `search`, nhưng trước khi áp dụng `filter`. Các key: `all`, `graded`, `ungraded`, `pending`, `wrong_answer`, `compile_error`, `needs_grading`, `error`.

**Response lỗi**: 403 người gọi không phải Teacher (kể cả Admin); 422 query sai kiểu hoặc limit ngoài giới hạn.

## GET /submissions/{submission_id} — Chi tiết bài nộp

**Response 200 OK**: `SubmissionDetailResponse`, gồm thông tin Student/Course/Lesson/Problem, code, language, status, compile_output, feedback, passed_count, tổng testcase, submitted_datetime và testcase. Testcase trả `input` là mảng đối số và `expected_output` là giá trị JSON.

Mỗi phần tử `testcases` có thêm `status` và `time`: kết quả chấm **thật** của testcase đó (`accepted`, `wrong_answer`, `runtime_error`, `time_limit_exceeded`, `compile_error`, `internal_error`, `skipped`). `status = null` với bài nộp chấm trước khi hệ thống lưu kết quả từng test; khi đó giao diện chỉ hiện tổng `passed_count/total_testcases`, không suy ra đúng/sai từng test theo thứ tự.

Trường `testcase_results` (danh sách `{index, is_sample, status, time}`, theo thứ tự testcase, **không kèm dữ liệu test**) có cùng ý nghĩa và là trường dùng chung với API của sinh viên. Danh sách rỗng khi bài chưa có kết quả từng test hoặc testcase của đề đã đổi sau khi chấm.

`time` của test `time_limit_exceeded` là giới hạn wall time đã áp dụng (Judge0 chỉ trả thời gian CPU gần 0 khi dừng vì wall clock).

**Response lỗi**

| Status | Khi nào |
|---|---|
| 403 | Người gọi không phải Teacher (kể cả Admin) |
| 404 | Submission không tồn tại hoặc nằm ngoài phạm vi Teacher |

## PATCH /submissions/{submission_id} — Cập nhật bài nộp

**Request body** (mọi field optional)

| Field | Kiểu | Ghi chú |
|---|---|---|
| feedback | string \| null | Tối đa 10.000 ký tự; chuỗi rỗng sau trim được lưu thành null |
| manual_score | float \| null | Điểm chấm tay, 0–10. Gửi `null` để xoá điểm tay; bỏ field thì giữ nguyên |

**Không sửa được `status`.** Trạng thái chấm (`accepted`, `wrong_answer`, ...) và `passed_count` chỉ do máy chấm ghi. Body có `status` khác `null` bị từ chối với 422, không field nào được cập nhật. Muốn chấm lại bài lỗi hệ thống dùng `POST /submissions/{submission_id}/regrade`; muốn đổi điểm dùng `manual_score`.

**Response 200 OK**: `SubmissionDetailResponse` sau cập nhật.

**Tương tác với máy chấm**: chỉ ghi `feedback`/`manual_score`, không thu hồi quyền chấm (lease) của worker đang chấm bài này; kết quả máy chấm trả về sau đó vẫn được lưu bình thường.

**Response lỗi**

| Status | Khi nào |
|---|---|
| 403 | Người gọi không phải Teacher (kể cả Admin) |
| 404 | Submission không tồn tại hoặc ngoài phạm vi Teacher |
| 422 | Body có `status` (`{"error_code": "INVALID_FORMAT", "message": "Không thể sửa trạng thái bài nộp: trạng thái do máy chấm quyết định"}`), hoặc `feedback`/`manual_score` sai định dạng, giới hạn |

## GET /submissions/mine/{submission_id} — Sinh viên xem kết quả bài nộp của mình

Chỉ chủ bài nộp (role Student). Bài của người khác trả 404 (không lộ sự tồn tại).

- `testcases`: **chỉ testcase mẫu** (`is_sample = true`), kèm `input`, `expected_output`, `status`, `time`.
- `testcase_results`: kết quả của **mọi** testcase (cả test ẩn) gồm `index`, `is_sample`, `status`, `time`. Không bao giờ chứa `input`/`expected_output` của test ẩn.

## GET /submissions/{submission_id}/result — Theo dõi kết quả chấm

Chỉ Student là chủ bài nộp; bài của người khác trả 404. Dùng cho cả bài trên lớp và bài luyện tập.

**Response 200 OK**: `submission_id`, `status`, `passed_count`, `total_testcases`, `compile_output`. `total_testcases` là số testcase lúc chấm; chưa chấm xong hoặc bài chấm trước khi có cột này thì là số testcase hiện tại của đề.

## POST /submissions/{submission_id}/regrade — Chấm lại bài lỗi hệ thống

Teacher (trong phạm vi lớp của mình). Bài luyện tập không thuộc lớp nào nên trả 404. Chỉ nhận bài có `status = internal_error`; reset `passed_count`, `total_testcases`, `compile_output`, token Judge0, `testcase_results` và lease chấm (`grading_claimed_at`), rồi ghi `queued_at` và đưa vào hàng đợi chấm. `submitted_datetime` giữ nguyên.

**Response 202 Accepted**: `{"submission_id": int, "status": "pending"}`. **409** nếu bài không ở trạng thái `internal_error`; **403** với Student và Admin.

## Chấm theo lô và dừng sớm

Backend gửi testcase lên Judge0 theo lô `GRADING_CHUNK_SIZE` (mặc định 10). Sau một lô có test `time_limit_exceeded`, các lô sau **không được gửi**; các test còn lại có `status = skipped` và tính là không đạt. Lô có `compile_error` cũng dừng (mọi test lỗi biên dịch như nhau, không biên dịch lại). Lý do: Judge0 chạy test gần như tuần tự, một bài lặp vô hạn trên 50 test có thể chiếm máy chấm khoảng 4 phút. Thời gian chờ mỗi lô = `max(GRADING_TIMEOUT_SECONDS, số test × wall time + GRADING_CHUNK_EXTRA_SECONDS)`.

## Chạy chung nhiều testcase

Khi `JUDGE_BATCH_TESTCASES=true` (mặc định), backend gửi mỗi lần chạy Judge0 tối đa `JUDGE_CASES_PER_RUN` testcase (mặc định 20), nên code chỉ biên dịch một lần cho cả lần chạy. Áp dụng cho chấm bài nộp, Run và chạy thử của admin. Testcase làm lần chạy chung dừng giữa chừng (lỗi, quá giờ, output hỏng) hoặc dùng quá giới hạn CPU riêng được chạy lại riêng theo cách ở mục trên, nên trạng thái của nó giống hệt cách chạy riêng. Các testcase sau nó được chạy chung lại ở vòng sau, tối đa 3 vòng, rồi chạy riêng. Nếu testcase chạy lại riêng bị `time_limit_exceeded` thì các testcase chưa chạy có `status = skipped`, như mục trên. Vì gửi theo thứ tự khác, tập testcase `skipped` có thể khác cách chạy riêng.

- `time` của testcase lấy từ lần chạy chung là thời gian CPU của riêng lời gọi hàm, không tính thời gian khởi động trình thông dịch hay JVM.
- C, C++ và Python chạy mỗi testcase trong một tiến trình con, nên biến toàn cục không giữ giá trị giữa các testcase. Java và JavaScript giữ biến static/toàn cục giữa các testcase của cùng một lần chạy, giống LeetCode. Mỗi testcase vẫn dùng một đối tượng `Solution` mới.

## Hai hàng đợi chấm

Bài trên lớp và bài luyện tập chấm ở hai nhóm worker riêng trong backend, `GRADING_WORKERS` (mặc định 4) và `PRACTICE_GRADING_WORKERS` (mặc định 1), để người luyện tập không làm chậm bài sát hạn trên lớp. Tổng hai số không nên vượt `COUNT` của Judge0. Khi backend khởi động, bài `pending`/`processing` được đưa lại vào đúng hàng đợi của nó.

- `submission.queued_at`: lần gần nhất bài vào hàng đợi. Rỗng thì dùng `submitted_datetime`. Judge0 lỗi thì bài được thử lại cho tới khi quá `PENDING_TTL_MINUTES` tính từ mốc này, sau đó thành `internal_error`.
- `submission.total_testcases`: số testcase lúc chấm xong; rỗng khi chưa chấm xong và với bài chấm trước khi có cột này. Cần cột này vì testcase của bài bank sửa được sau khi đã có bài nộp.
- Bài `accepted` (cả trên lớp lẫn luyện tập) được ghi vào tiến độ luyện tập sau khi kết quả đã lưu; bước đó lỗi thì kết quả chấm không đổi.

## Nhận bài chấm và chống chấm trùng

- Worker nhận bài bằng một UPDATE có điều kiện trên `submission.grading_claimed_at` (lease): chỉ nhận được bài `pending`, hoặc `processing` mà lease trống/đã hết hạn. Nhờ vậy khôi phục lúc khởi động backend và lượt enqueue mới không chấm trùng một bài.
- Lease mặc định 120 giây (`GRADING_LEASE_SECONDS`). Trong lúc chờ Judge0, worker gia hạn lease mỗi 1/4 thời hạn. Worker chết (backend dừng giữa chừng) thì sau tối đa một lease, worker khác nhận lại bài.
- Bài đang được worker khác giữ lease thì được hẹn kiểm tra lại lúc lease hết hạn.
- Mọi lần ghi của worker (lưu token, gia hạn, ghi kết quả) đều kèm điều kiện lease còn đúng giá trị worker đã ghi. Worker mất lease (hết hạn hoặc bị worker khác nhận) thì bỏ kết quả.
- Bài nộp bị xoá trong lúc chấm (Admin xoá cưỡng bức lớp học phần) thì worker dừng và bỏ qua, không chấm lại.
- Ghi kết quả xong thì lease được trả về `null`.

## Chưa triển khai

Assignment grade/publish và phúc khảo chưa có. Nhóm đã bỏ chức năng phát hiện đạo văn (trước đây chỉ hiển thị số liệu giả) khỏi phạm vi đồ án.
