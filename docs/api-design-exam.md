# Thiết kế API — Bài kiểm tra (Exam)

## Quy ước

- Exam thuộc một Course (`exam.course_id`) và chứa trực tiếp các Problem riêng qua `Problem.exam_id`. Problem của Exam **không thuộc ngân hàng đề**: một Problem thuộc ngân hàng khi `lesson_id IS NULL AND exam_id IS NULL` (xem `api-design-problem.md`).
- Chỉ Teacher chủ Course được tạo/sửa/xoá Exam, đổi đề và cấp thêm lượt (`require_role(Role.TEACHER)`). Admin chỉ xem được Exam và lượt làm bài; gọi API ghi sẽ nhận 403.
- Student phải đang ghi danh trong Course mới làm bài được. Trong lúc làm bài, Student chỉ thấy testcase mẫu và không thấy `hint`.
- Mọi thời điểm là ISO-8601 có offset. Request gửi thời điểm không có offset sẽ nhận 422.
- `status` của Exam được tính từ giờ server: `upcoming` (trước `open_at`), `open` (từ `open_at` tới trước `close_at`), `closed`.

### Lượt làm bài (ExamAttempt)

- Mỗi lần bấm "Bắt đầu" tạo một lượt có `attempt_no` tăng dần. Số lượt được phép = `max_attempts` + `extra_attempts`, trong đó `extra_attempts` là số lượt GV cấp thêm cho riêng SV đó.
- `deadline_at = min(started_at + duration_minutes, close_at)`. Server giữ đồng hồ, nên tải lại trang không đặt lại được thời gian.
- Trong lượt, SV **chạy thử** với test mẫu và **nộp riêng từng bài** để chấm với mọi testcase. Nộp riêng được nhiều lần, không kết thúc lượt và không ảnh hưởng bài khác; mỗi bài phải chấm xong và cách lần nộp trước ít nhất 30 giây mới nộp lại được. SV chỉ thấy số test đúng, không thấy nội dung test ẩn.
- Code được lưu nháp (`exam_draft`, mỗi bài một bản). Khi lượt kết thúc, server tạo một Submission (`exam_attempt_id`, `status = pending`) từ bản nháp cuối của mỗi bài sinh viên đã làm rồi đưa vào hàng đợi chấm như bài nộp thường. Code và ngôn ngữ giống hệt một lần đã nộp riêng trong lượt thì không nộp lại, trừ khi lần đó bị `internal_error`. Bài để trống hoặc còn nguyên starter code (so sau khi bỏ khoảng trắng đầu/cuối) được coi là chưa làm: không tạo Submission, không tốn lượt chấm, và tính 0 điểm.
- Chốt lượt là thao tác idempotent: một câu `UPDATE ... WHERE status = 'in_progress'` bảo đảm mỗi lượt chỉ được chốt một lần, kể cả khi client và server cùng chốt.
- `end_reason` cho biết vì sao lượt kết thúc:

| Giá trị | Ai ghi | Khi nào |
|---|---|---|
| `manual` | client | SV bấm "Kết thúc bài thi" |
| `timeout` | client | Đồng hồ phía client về 0 |
| `fullscreen_exit` | client | SV thoát toàn màn hình và không quay lại trong 10 giây (hoặc bấm "Thoát và nộp bài") |
| `tab_hidden` | client | SV chuyển tab hoặc thu nhỏ cửa sổ |
| `window_blur` | client | SV chuyển sang cửa sổ khác mà trang thi vẫn hiển thị (vd màn hình thứ hai) và không quay lại trong 5 giây |
| `page_leave` | client/server | SV đóng, tải lại trang hoặc điều hướng khỏi phòng thi. Cũng dùng khi server chốt lượt dở lúc SV mở lại trang hoặc bắt đầu lượt mới |
| `server_expired` | server | Đã quá `deadline_at + 30s` mà client chưa nộp (trình duyệt sập, mất mạng). Luồng nền `exam_sweeper` quét khoảng 30 giây một lần, các API đọc của SV cũng chốt luôn khi gặp lượt quá hạn |

- **Thời gian ân hạn** 30 giây sau `deadline_at`: trong khoảng này `submit` vẫn lưu `items` gửi kèm. Sau đó server bỏ qua `items`, nộp bản nháp đã lưu và ghi `end_reason = server_expired`.

### Điểm

- Điểm một bài trong lượt dùng `problem_score` như bài thường (thang 10: `manual_score` nếu có, nếu không `10 × passed_count / total_number_testcase`).
- Một bài có nhiều lần nộp trong lượt thì lấy một lần để tính điểm, ưu tiên: có `manual_score` > `passed_count` cao hơn > nộp muộn hơn (giống bài thường). Vì vậy code nộp lúc kết thúc lượt không làm giảm điểm đã có; còn khi GV sửa điểm tay một lần nộp thì điểm đó được dùng dù lần khác cao hơn.
- Điểm lượt = trung bình điểm các bài của Exam, bài không nộp tính 0. Khi còn bài đang chấm, lượt trả `grading = true` và `score` là điểm tạm (bài chưa chấm xong tính 0); frontend hiển thị "Đang chấm" thay cho điểm. Lượt đang làm (`in_progress`) có `score = null`.
- Điểm Exam của SV = điểm cao nhất trong các lượt đã nộp (lượt đang chấm dùng điểm tạm, chỉ có thể tăng khi chấm xong). SV chưa làm lượt nào: `null` ở API exam, tính 0 trong bảng điểm.
- Điểm tổng của khoá theo `Course.exam_weight_percent` (w) được mô tả ở `api-design-course.md`. Mọi công thức nằm trong `modules/courses/grade_service.py`.

## API cho Teacher/Admin

Tiền tố: `/courses/{course_id}/exams`. Teacher phải là chủ Course. Admin chỉ gọi được các API `GET`.

### GET /courses/{course_id}/exams — Danh sách bài kiểm tra

**Response 200 OK**: `ExamResponse[]` (không kèm `problems`).

`ExamResponse`

| Field | Kiểu | Ghi chú |
|---|---|---|
| exam_id | int | |
| course_id | string | |
| title | string | |
| description | string \| null | |
| duration_minutes | int | |
| open_at, close_at | datetime | |
| max_attempts | int | |
| status | `upcoming` \| `open` \| `closed` | |
| problem_count | int | |
| attempt_count | int | Số lượt đã bắt đầu của mọi SV. Lớn hơn 0 thì không đổi đề được nữa |
| problems | `ExamProblemSummary[]` | Chỉ có ở API chi tiết và các API trả về sau khi đổi đề: `{id, code, title, level, total_number_testcase, tags}` |

### POST /courses/{course_id}/exams — Tạo bài kiểm tra

**Request body**

| Field | Kiểu | Bắt buộc | Ghi chú |
|---|---|---|---|
| title | string | có | 1–255 ký tự, trim |
| description | string \| null | không | tối đa 10000 ký tự |
| duration_minutes | int | có | 1–600, không dài hơn `close_at - open_at` |
| open_at | datetime | có | phải trước `close_at` |
| close_at | datetime | có | |
| max_attempts | int | không | 1–20, mặc định 1 |

**Response 201 Created**: `ExamResponse`.

**Response lỗi**: 403 không phải Teacher chủ Course; 404 Course không tồn tại; 422 dữ liệu sai (tiêu đề rỗng, `open_at >= close_at`, thời lượng dài hơn khung giờ, thiếu offset).

### GET /courses/{course_id}/exams/{exam_id} — Chi tiết

**Response 200 OK**: `ExamResponse` kèm `problems`. **Lỗi**: 403, 404.

### PATCH /courses/{course_id}/exams/{exam_id} — Sửa

Body giống POST nhưng mọi field đều tuỳ chọn. Field không gửi hoặc gửi `null` được giữ nguyên, riêng `description: null` sẽ xoá mô tả. `start_datetime`/`end_datetime` của các bài trong đề được đồng bộ theo `open_at`/`close_at`. Đổi thời lượng hoặc khung giờ chỉ áp dụng cho các lượt bắt đầu sau đó; `deadline_at` của lượt đang làm không đổi. Thời lượng và khung giờ sau khi sửa phải thoả điều kiện như khi tạo, kể cả khi chỉ gửi một trong các field đó.

**Response 200 OK**: `ExamResponse` kèm `problems`. **Lỗi**: 403, 404, **409** khi giảm `max_attempts` làm tổng số lượt của một SV thấp hơn số lượt SV đó đã làm, 422.

### DELETE /courses/{course_id}/exams/{exam_id} — Xoá

Xoá Exam cùng các bài, testcase và lượt cấp thêm của nó. **Response 204**. **Lỗi**: 403, 404, **409** khi đã có SV làm bài.

### POST /courses/{course_id}/exams/{exam_id}/problems — Thêm bài có sẵn

**Request body**: `{ "problem_ids": [1, 2] }` (1–50 phần tử, phần tử trùng bị bỏ). Bài nguồn có thể từ ngân hàng đề hoặc từ Lesson/Exam của Course mà Teacher sở hữu. Mỗi bài được sao chép thành bản riêng kèm testcase, với `exam_id` là Exam đích và khung giờ theo Exam. Bài nguồn giữ nguyên.

**Response 200 OK**: `ExamResponse` kèm `problems`. **Lỗi**: 403 (kể cả khi không có quyền sao chép bài nguồn), 404, **409** khi đã có lượt làm bài, 422.

### POST /courses/{course_id}/exams/{exam_id}/problems/new — Tạo bài mới trong đề

Body giống `POST /problems` (`ProblemCreateRequest`, xem `api-design-problem.md`). Bài chỉ nằm trong Exam, không tạo bản trong ngân hàng.

**Response 201 Created**: `ProblemDetailResponse`. **Lỗi**: 403, 404, 409 (đã có lượt làm bài), 422.

### GET /courses/{course_id}/exams/{exam_id}/problems/{problem_id} — Xem bài trong đề

Trả `ProblemDetailResponse` đầy đủ, gồm cả testcase ẩn. Student nhận 403. **Lỗi**: 403, 404.

### DELETE /courses/{course_id}/exams/{exam_id}/problems/{problem_id} — Gỡ bài

**Response 204**. **Lỗi**: 403, 404, 409 khi đã có lượt làm bài.

Bài trong Exam không sửa được. Muốn đổi thì gỡ bài rồi thêm lại, và chỉ làm được khi chưa có ai làm bài.

### GET /courses/{course_id}/exams/{exam_id}/attempts — Lượt làm bài theo sinh viên

**Response 200 OK**: `ExamAttemptsResponse`

```json
{
  "exam_id": 3,
  "students": [
    {
      "student_id": "uuid", "student_code": "6751071001", "full_name": "Nguyễn Văn A", "class_id": "CQ.67.CNTT",
      "attempts_allowed": 3, "extra_attempts": 1, "best_score": 8.5,
      "attempts": [ /* AttemptSummary[] */ ]
    }
  ]
}
```

Danh sách gồm mọi SV đang ghi danh, kể cả SV chưa làm bài (`attempts = []`).

`AttemptSummary`: `{attempt_id, attempt_no, started_at, deadline_at, submitted_at, status, end_reason, score, grading}`.

### GET /courses/{course_id}/exams/{exam_id}/attempts/{attempt_id} — Chi tiết một lượt

**Response 200 OK**: `TeacherAttemptDetailResponse` = `AttemptResultResponse` (xem bên dưới) cộng thêm `student_id`, `student_code`, `full_name`. Mỗi bài và mỗi phần tử của `submissions` có thêm `submitted_code`, tức code SV đã nộp.

### POST /courses/{course_id}/exams/{exam_id}/students/{student_id}/allowance — Cấp thêm lượt

**Request body**: `{ "additional_attempts": 1 }` (1–20). Giá trị này được **cộng dồn** vào `extra_attempts` hiện có, nên tổng số lượt tăng đúng bằng số đã gửi. Ví dụ đề có 2 lượt, cấp lần lượt 1, 1, 2, 1 thì tổng là 3, 4, 6, 7. Không có API giảm số lượt đã cấp. Hai lần cấp cùng lúc đều được cộng. API không idempotent: gửi lại là cấp thêm lần nữa.

**Response 200 OK**: `ExamAttemptsResponse`. **Lỗi**: 403; 404 khi SV không tồn tại hoặc không thuộc Course; **409** khi tổng sau khi cấp vẫn thấp hơn số lượt SV đã làm; 422 khi `additional_attempts` không phải số nguyên từ 1 đến 20.

## API cho Student

### GET /student/courses/{course_id}/exams — Danh sách bài kiểm tra của lớp

**Response 200 OK**: `StudentExamResponse[]`

| Field | Kiểu | Ghi chú |
|---|---|---|
| exam_id, course_id, title, description, duration_minutes, open_at, close_at, status, problem_count | | như `ExamResponse` |
| attempts_allowed | int | `max_attempts + extra_attempts` |
| attempts_used | int | |
| best_score | float \| null | |
| attempts | `AttemptSummary[]` | theo `attempt_no` tăng dần |
| server_now | datetime | Giờ server lúc trả lời. Frontend dùng để báo thời gian thực còn lại khi SV vào muộn |

**Lỗi**: 403 không phải Student hoặc chưa ghi danh; 404 Course không tồn tại.

### GET /student/courses/{course_id}/exams/{exam_id} — Chi tiết

**Response 200 OK**: `StudentExamResponse`. Không trả đề bài. Lượt quá hạn được chốt trước khi trả kết quả.

### POST /student/courses/{course_id}/exams/{exam_id}/attempts — Bắt đầu lượt

Không có body. Nếu SV còn một lượt `in_progress` (trang cũ bị đóng mà chưa kịp nộp), server chốt lượt đó với `page_leave` trước rồi mới tạo lượt mới. Server khoá đọc dòng `exam` và khoá ghi dòng `enrollment` của SV trong lúc tạo lượt: hai request bắt đầu cùng lúc chỉ tạo một lượt, và thao tác đổi/xoá đề (khoá ghi dòng `exam`) không chen vào giữa được.

**Response 201 Created**: `AttemptStartResponse`

| Field | Kiểu | Ghi chú |
|---|---|---|
| attempt | `AttemptSummary` | lượt vừa tạo |
| server_now | datetime | Client dùng để tính độ lệch đồng hồ so với server |
| problems | `ExamProblemForStudent[]` | `{id, code, title, description, constraints, level, time_limit_seconds, tags, samples: [{input, expected_output}], starter_codes, supported_languages}`. Không có `hint` và testcase ẩn |
| closed_previous_attempt | bool | `true` nếu vừa chốt một lượt dở |

**Response lỗi**

| Status | Khi nào |
|---|---|
| 403 | Không phải Student hoặc chưa ghi danh |
| 404 | Course hoặc Exam không tồn tại |
| 409 | Exam chưa mở hoặc đã đóng; Exam chưa có bài; đã dùng hết lượt; request khác vừa bắt đầu lượt cùng lúc |

### PUT /exam-attempts/{attempt_id}/drafts — Lưu nháp

**Request body**: `{ "items": [{ "problem_id": 9, "language": "python", "code": "..." }] }` (tối đa 50 phần tử; `code` được phép rỗng, tối đa `MAX_CODE_BYTES`). Mỗi bài được upsert một bản nháp. Frontend gọi khoảng 15 giây một lần khi code có thay đổi.

**Response 204**. **Lỗi**: 404 khi lượt không phải của SV hoặc bài không thuộc đề; 409 `EXAM_ATTEMPT_ENDED` khi lượt đã kết thúc hoặc đã quá hạn ân hạn; 422 khi ngôn ngữ sai hoặc không được bài hỗ trợ.

### POST /exam-attempts/{attempt_id}/run — Chạy thử

**Request body**: `{ "problem_id": 9, "language": "python", "code": "..." }`. Chỉ chạy với testcase mẫu, giống `POST .../problems/{id}/run` của bài thường (dùng chung `run_samples` và giới hạn số lần chạy đồng thời).

**Response 200 OK**: `RunResponse`. **Lỗi**: 404, 422, và 409 với hai loại mã: `EXAM_ATTEMPT_ENDED` khi lượt đã kết thúc hoặc hết giờ (frontend rời phòng thi); mã khác khi chưa chạy thử được, vd đang có lượt chạy thử khác hoặc bài không có testcase mẫu (frontend chỉ báo lỗi, lượt thi vẫn tiếp tục).

### POST /exam-attempts/{attempt_id}/problems/{problem_id}/submit — Nộp riêng một bài

**Request body**: `{ "language": "python", "code": "..." }`. Tạo một Submission chấm với mọi testcase (kể cả test ẩn) và lưu code làm bản nháp của bài. Lượt vẫn tiếp tục.

**Response 202 Accepted**: `{ "submission_id": 120, "status": "pending", "cooldown_seconds": 30 }`. Frontend poll `GET .../result` mỗi 2 giây tới khi chấm xong.

**Response lỗi**

| Status | Khi nào |
|---|---|
| 404 | Lượt không phải của SV hoặc bài không thuộc đề |
| 409 `EXAM_ATTEMPT_ENDED` | Lượt đã kết thúc hoặc hết giờ |
| 409 `CONFLICT` | Lần nộp trước của bài này đang chấm; bài chưa có testcase |
| 422 | Code rỗng, quá dài hoặc còn nguyên starter code; ngôn ngữ sai hoặc không được bài hỗ trợ |
| 429 `EXAM_SUBMIT_TOO_SOON` | Chưa đủ 30 giây từ lần nộp trước của bài này |

Server khoá dòng `exam_attempt` trong lúc nhận bài, nên bấm nộp hai lần cùng lúc chỉ tạo một Submission và không có bài nộp riêng nào được tạo sau khi lượt đã chốt.

### POST /exam-attempts/{attempt_id}/submit — Nộp bài / kết thúc lượt

**Request body**

| Field | Kiểu | Ghi chú |
|---|---|---|
| reason | `manual` \| `timeout` \| `fullscreen_exit` \| `tab_hidden` \| `window_blur` \| `page_leave` | mặc định `manual` |
| items | `{problem_id, language, code}[]` \| null | Code mới nhất, được lưu trước khi chốt (nếu chưa quá ân hạn). Khác với API lưu nháp, mục không hợp lệ (bài không thuộc đề, ngôn ngữ lạ hoặc bài không hỗ trợ, code quá `MAX_CODE_BYTES`) **bị bỏ qua chứ không báo lỗi**, để việc chốt lượt không bao giờ hỏng vì một mục sai. Bài có mục bị bỏ dùng bản nháp đã lưu |

Khi trang bị đóng, frontend gửi request bằng `fetch(..., { keepalive: true })` với header `Authorization`. Trình duyệt giới hạn body keepalive khoảng 64KB, nên nếu body lớn hơn thì frontend bỏ `items` và server nộp bản nháp đã lưu. Khi chuyển tab (`tab_hidden`) trang vẫn còn sống, nên body quá giới hạn được gửi bằng request thường kèm đủ `items`.

Nộp lỗi do mạng hoặc 5xx thì frontend giữ phòng thi cùng code, tự nộp lại mỗi 5 giây và chỉ rời phòng thi khi server đã nhận. Nếu lúc nộp lại đã quá ân hạn thì server dùng bản nháp đã lưu.

Gọi lại API này khi lượt đã nộp vẫn nhận 200 kèm kết quả hiện tại (idempotent).

**Response 200 OK**: `AttemptResultResponse`. **Lỗi**: 404 (lượt không phải của SV); 422 chỉ khi body sai cấu trúc (vd `reason` ngoài danh sách).

### GET /exam-attempts/{attempt_id}/result — Kết quả lượt

**Response 200 OK**: `AttemptResultResponse`

```json
{
  "exam_id": 3,
  "attempt": { "attempt_id": 77, "attempt_no": 1, "status": "submitted", "end_reason": "manual", "score": 7.5, "grading": false, "...": "..." },
  "problems": [
    {
      "problem_id": 9, "code": "SUM2", "title": "Tổng hai số",
      "submitted": true, "submission_id": 120, "language": "python", "status": "wrong_answer",
      "passed_count": 3, "total_testcases": 4, "score": 7.5, "compile_output": null,
      "submissions": [
        { "submission_id": 118, "submitted_datetime": "...", "language": "python", "status": "compile_error", "passed_count": 0, "score": 0.0, "compile_output": "..." },
        { "submission_id": 120, "submitted_datetime": "...", "language": "python", "status": "wrong_answer", "passed_count": 3, "score": 7.5, "compile_output": null }
      ]
    }
  ]
}
```

Các field của bài nộp (`submission_id`, `status`, `score`...) là của lần nộp được tính điểm; `submissions` liệt kê mọi lần nộp trong lượt theo thứ tự cũ trước mới sau. Gọi được cả khi lượt đang làm (`attempt.score = null`).

SV thấy điểm và số test đúng ngay khi chấm xong, nhưng không thấy nội dung testcase ẩn. Frontend poll API này khi `attempt.grading = true`.

## Ảnh hưởng tới module khác

- **Bảng điểm khoá học**: có thêm `exams`, `exam_scores`, `exam_total` và trọng số `exam_weight_percent` (xem `api-design-course.md`). File xlsx có thêm cột "Kiểm tra: {tên}" và "KIỂM TRA: TỔNG".
- **Submission**: có thêm `exam_attempt_id`. Danh sách bài nộp của Lesson không gồm bài nộp của Exam. Bài nộp của Exam không dùng được AI review (403). Teacher chủ lớp xem chi tiết, chấm lại bài `internal_error`, sửa điểm và nhận xét qua API `/submissions/{submission_id}` như bài thường (xem `api-design-submission.md`).
- **Xoá khoá học**: bị chặn (409) khi Exam đã có lượt làm bài, kể cả lượt đang làm hoặc nộp trống. Khi xoá được (hoặc Admin dùng `force=true`) thì xoá luôn Exam, lượt làm bài, bản nháp, lượt cấp thêm và bài/testcase/bài nộp của Exam.
