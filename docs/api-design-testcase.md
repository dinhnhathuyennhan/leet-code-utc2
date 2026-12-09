# Thiết kế API — Quản lý Testcase

## Quy ước

- Testcase thuộc trực tiếp Problem; chưa có AssignmentTestcase snapshot.
- Khi tạo Problem bank qua `POST /problems`, testcase ban đầu được gửi trong body và gắn với Problem có `lesson_id = null`.
- Base path: `/courses/{course_id}/lessons/{lesson_id}/problems/{problem_id}/testcases` (ký hiệu `BASE`).
- Các thao tác ghi (thêm, sửa, xoá, đổi mẫu hàng loạt, upload) chỉ dành cho Teacher chủ Course (`require_role(Role.TEACHER)`). Admin chỉ xem: danh sách, tải về (`/download`) và kiểm tra payload (`/preview`); gọi API ghi nhận 403.
- Không cho thay testcase khi Problem đã có Submission.
- Chỉ có một cách chấm theo chữ ký hàm (`signature`, xem `api-design-problem.md`). `input` là mảng đối số JSON, đúng số lượng `signature.params` và mỗi phần tử đúng kiểu tham số tương ứng; `expected_output` là giá trị JSON đúng kiểu `signature.return_type`; hàm `void` thì `expected_output` là giá trị tham số đầu tiên sau khi gọi (đúng kiểu tham số đầu), `void` không có tham số ⇒ `null`. Testcase sai kiểu bị từ chối 422 với vị trí cụ thể, ví dụ `Testcase #3, tham số target: cần int (số nguyên 32-bit; số lớn hơn hãy dùng long), nhận "5"` (lỗi trong mảng có chỉ số, ví dụ `tham số nums[2]`).
- Testcase luôn lưu dạng JSON (DB không còn cột loại testcase); response và file export vẫn trả cố định `input_type=json_args`, `expected_output_type=json`, request không cần gửi (gửi giá trị khác ⇒ 422). Chế độ stdin/stdout đã bị bỏ.
- Mỗi Problem mới/cập nhật phải có 10–50 testcase tổng cộng, ít nhất 3 mẫu và 5 ẩn; thêm testcase bị chặn ở 50 và xóa/phân loại không được làm vi phạm các mức tối thiểu.
- So sánh kết quả JSON: số nguyên so sánh chính xác; khi một trong hai bên là số thực thì so sánh có dung sai (`rel_tol = 1e-9`, `abs_tol = 1e-9`), nên hàm trả `double` mà ra `1` vẫn khớp `1.0`; chuỗi, bool, null, thứ tự phần tử của list và tập key của object so sánh chính xác.
- Run của Student chỉ chạy testcase mẫu và không tạo Submission; Submit chạy toàn bộ testcase (mẫu và ẩn) và tạo Submission. Hai luồng dùng chung cách so sánh. Admin chạy thử (preview) chạy toàn bộ testcase và không tạo Submission.

## GET /courses/{course_id}/lessons/{lesson_id}/problems/{problem_id}/testcases — Danh sách testcase

**Query**: `is_sample` (boolean, không bắt buộc).

Người dùng có quyền xem Course được gọi. Student luôn chỉ nhận testcase `is_sample=true`, bất kể filter gửi lên.

**Response 200 OK**

| Field | Kiểu | Ghi chú |
|---|---|---|
| testcases | array | Mỗi phần tử có id, input, expected_output, is_sample, input_type, expected_output_type |
| total_sample | int | Tổng testcase mẫu của Problem |
| total_hidden | int | Tổng testcase ẩn; hiện có trả cả cho Student |

**Response lỗi**: 403 không có quyền xem Course; 404 Problem không tồn tại/không thuộc Lesson hoặc chưa mở với Student.

## POST /courses/{course_id}/lessons/{lesson_id}/problems/{problem_id}/testcases — Thêm testcase

**Request body**

| Field | Kiểu | Bắt buộc | Ghi chú |
|---|---|---|---|
| input | array | có | Mảng đối số theo thứ tự `signature.params`, đúng kiểu |
| expected_output | JSON value | có | Giá trị hàm cần trả về, đúng kiểu `signature.return_type` |
| is_sample | boolean | không | Mặc định false |

**Response 200 OK**: `ProblemDetailResponse` sau khi thêm.

**Response lỗi**: 403 không có quyền; 404 Problem không hợp lệ; 409 Problem đã có Submission hoặc đã đủ 50 testcase; 422 body sai định dạng.

## PATCH /courses/{course_id}/lessons/{lesson_id}/problems/{problem_id}/testcases/{testcase_id} — Cập nhật testcase

**Request body**: `input`, `expected_output`, `is_sample` optional; field không gửi được bỏ qua. Kiểu input/output phải khớp chữ ký của Problem.

**Response 200 OK**: `ProblemDetailResponse`.

**Response lỗi**: 403 không có quyền; 404 testcase không tồn tại/không thuộc Problem; 409 Problem đã có Submission; 422 body sai định dạng.

## DELETE /courses/{course_id}/lessons/{lesson_id}/problems/{problem_id}/testcases/{testcase_id} — Xóa testcase

**Response**: `204 No Content`.

**Response lỗi**: 403 không có quyền; 404 testcase không thuộc Problem; 409 Problem đã có Submission; 422 nếu xóa sẽ làm tổng testcase dưới 10 hoặc thiếu sample/hidden tối thiểu.

## PATCH /courses/{course_id}/lessons/{lesson_id}/problems/{problem_id}/testcases/batch — Đổi trạng thái mẫu hàng loạt

**Request body**

| Field | Kiểu | Bắt buộc | Ghi chú |
|---|---|---|---|
| testcase_ids | int[] | có | Không được rỗng; mọi ID phải thuộc Problem |
| is_sample | boolean | có | Trạng thái mới |

**Response 200 OK**: `ProblemDetailResponse`.

**Response lỗi**: 403 không có quyền; 404 một hoặc nhiều testcase không thuộc Problem; 409 Problem đã có Submission; 422 danh sách rỗng/sai định dạng.

## POST /courses/{course_id}/lessons/{lesson_id}/problems/{problem_id}/testcases/preview — Kiểm tra payload

**Request body**: `{ "testcases": [...] }`; danh sách không được rỗng.

Không ghi database. Payload phải có 10–50 testcase, ít nhất 3 mẫu và 5 ẩn; mỗi testcase phải khớp chữ ký của Problem (số đối số, kiểu từng đối số, kiểu trả về). Nếu gửi `input_type`/`expected_output_type` thì chỉ nhận `json_args`/`json`. `is_sample` nếu gửi phải là boolean.

**Response 200 OK**: `valid`, `count`, `sample_count`, `hidden_count`, `errors` (index 1-based và message), `warnings`.

**Response lỗi**: 403 không phải Admin/Teacher hoặc không có quyền xem Course; 404 Problem không tồn tại/không thuộc Lesson; 409 Problem cũ chưa có `signature` (cần import lại); 422 payload rỗng/sai cấu trúc cấp ngoài.

Lỗi kiểu của từng testcase nằm trong `errors` (không trả 422), ví dụ `{ "index": 3, "message": "Testcase #3, expected_output: cần int (...), nhận \"5\"" }`. Testcase sai kiểu không được tính vào `sample_count`/`hidden_count`.

## GET /courses/{course_id}/lessons/{lesson_id}/problems/{problem_id}/testcases/download — Tải testcase

**Query**: `format` là `json` (mặc định) hoặc `zip`.

Admin (mọi Course, chỉ để xem) và Teacher chủ Course tải toàn bộ testcase, gồm input/output testcase ẩn. ZIP chứa một file JSON.

**Response 200 OK**: file JSON hoặc ZIP, `Content-Disposition` đặt tên `testcases_{problem_id}.{format}`.

**Response lỗi**: 403 không có quyền; 404 Problem không hợp lệ; 422 format ngoài `json`, `zip`.

## POST /courses/{course_id}/lessons/{lesson_id}/problems/{problem_id}/testcases/upload — Thay toàn bộ testcase từ file

File upload JSON hoặc ZIP chứa JSON; tối đa 5 MB, phần ZIP giải nén tối đa 20 MB. Testcase phải khớp chữ ký của Problem; `is_sample` nếu có phải là boolean. File export có marker `input_type` và `expected_output_type` (`json_args`/`json`) nên có thể upload lại; file chứa testcase `stdin`/`stdout` cũ bị từ chối. Payload rỗng hoặc sai định dạng bị từ chối. Thay đổi bị chặn khi Problem đã có Submission.

**Response 200 OK**: `ProblemDetailResponse`.

**Response lỗi**: 403 không có quyền; 404 Problem không hợp lệ; 409 đã có Submission; 422 file/payload sai, số lượng testcase ngoài 10–50 hoặc vượt giới hạn file.

Các route theo `BASE` chỉ quản lý testcase của Problem đã gắn Lesson. Problem bank không có route riêng để đọc hoặc sửa testcase sau khi tạo; khi bank Problem được thêm vào Lesson, các testcase của nó được sao chép cùng Problem và sau đó có thể quản lý trên bản Lesson qua `BASE`.