# Chiến lược kiểm thử — Chấm Code

Tài liệu này trả lời ba câu hỏi:

1. Dự án đang có những loại test nào, số lượng bao nhiêu, test đang dồn vào đâu.
2. Doanh nghiệp thường kiểm thử sản phẩm theo quy trình nào.
3. Theo quy trình đó, test nào đang loãng (ngừng đầu tư thêm), module và luồng nghiệp vụ nào phải test kỹ.

Cập nhật 31/12/2026: bảng 1.1 (E2E, PostgreSQL), mục 5.2, mục 6 và mục 5.3 về khu luyện tập. Số liệu còn lại lấy trên nhánh `develop` ngày 04/12/2026: backend đếm bằng `pytest --collect-only -q` (đã tính cả `parametrize`), frontend đếm số `it(...)`/`test(...)` trong `*.test.ts(x)`. Cập nhật lại khi số liệu thay đổi nhiều.

---

## 1. Hiện trạng

### 1.1. Các loại test

| Loại | Vị trí | Số lượng | Chạy trong CI? |
|---|---|---|---|
| Unit (backend) | `backend/tests/unit` | 46 file, **967** case | Có |
| Integration (backend) | `backend/tests/integration/api`: gọi HTTP qua `TestClient`, DB SQLite in-memory, Judge0 giả lập | 16 file, **336** case | Có |
| Unit/Component (frontend) | Vitest + MSW, `frontend/src/**/*.test.ts(x)` | 25 file, **190** case | Có |
| Integration trên PostgreSQL (backend) | `backend/tests/integration/postgres`: khoá dòng, chạy đồng thời, migration | 6 file, **27** case (31/12/2026) | Có, job `backend-postgres`. Không đặt `RUN_POSTGRES_TESTS=1` thì tự bỏ qua |
| E2E | `frontend/e2e/{access,admin,teacher,student,ai-review}`: Playwright | 6 file `*.spec.ts` | `access`, `admin`, `teacher`: **tự động mỗi đêm** (`e2e.yaml`). `student`, `ai-review`: chưa nằm trong workflow, chạy tay |
| UI automation | `tools/selenium-tests/`: Selenium, trỏ tới môi trường đã deploy | 54 test case | **Tự động mỗi đêm** (`selenium.yaml`) |

Nhận xét:

- **Unit và integration: đủ.** Tổng 1.303 case backend, chạy khoảng 5,5 phút.
- **E2E và UI automation: đã chạy theo lịch mỗi đêm và chạy tay được, không chạy ở từng PR.** `e2e.yaml` dựng PostgreSQL, backend và frontend tạm, không có Judge0 và Ollama. `selenium.yaml` chạy trên môi trường đã deploy, cần khai báo tài khoản admin trong secrets. Luồng cần Judge0 của Playwright (`student`) và AI review vẫn phải chạy tay.
- **Test "chết"** nêu ở mục 4.1 (`backend/tests/e2e/`, `test_edge_cases_main_legacy.py`) đã được xoá.
- Phần lớn test backend chạy trên **SQLite**, vốn bỏ qua mọi mệnh đề khoá dòng. Khoá, chạy đồng thời và migration được kiểm trên PostgreSQL thật ở `tests/integration/postgres`.

Tỉ lệ ngày 04/12/2026 tính theo số case: unit 74%, integration 26%; khi đó chưa có E2E tự động.

### 1.2. Test đang dồn vào đâu (backend)

"Mật độ" = số test trên 100 dòng code của module. Mật độ cao ở module đơn giản là dấu hiệu test loãng; mật độ thấp ở module phức tạp là dấu hiệu thiếu test.

| Module | Số test | Dòng code | Mật độ | Đánh giá |
|---|---:|---:|---:|---|
| `classrooms` (CRUD mã lớp hành chính) | 187 | 327 | **57** | Quá dày so với độ phức tạp |
| `users` | 188 | 602 | 31 | Dày, nhiều test schema |
| `auth` | 106 | 422 | 25 | Hợp lý: bảo mật |
| `courses` (gồm tính điểm) | 202 | 1.131 | 18 | Hợp lý |
| `enrollments` | 60 | 282 | 21 | Hợp lý |
| `students` (import Excel) | 62 | 436 | 14 | Hợp lý |
| `ai_review` | 82 | 633 | 13 | Hợp lý |
| `lessons` | 34 | 369 | 9 | Hơi mỏng |
| `problems` | 102 | 1.206 | 8 | Mỏng |
| `submissions` (nộp bài + chấm Judge0 + harness) | 176 | 2.511 | **7** | **Thiếu**, đây là lõi hệ thống |
| `testcases` | 19 | 616 | **3** | **Thiếu** |

Chỗ trống cụ thể trong phần chấm bài:

- *(Cập nhật 05/12/2026: `harness.py` đã được thay bằng gói `submissions/judge0/signature/` và xoá; mục này giữ để tham khảo.)* `submissions/judge0/harness.py` (798 dòng, file phức tạp nhất): phần phân tích chữ ký hàm và sinh code cho C/C++ (`_parse_cpp_signature`, `build_cpp_function_source`, `_parse_c_signature`, `build_c_function_source`, `_c_type_kind`, khoảng 400 dòng) **không có test trực tiếp**. `validate_starter_codes` cũng vậy. Test harness hiện có tập trung vào Python/JS.
- `tests/integration/api/test_submissions.py` chỉ có 3 test, đều về regrade. Chưa có integration test cho luồng nộp bài → chấm → kết quả → điểm.

### 1.3. Frontend

| Nhóm | Số test | Đánh giá |
|---|---:|---|
| AI review (`ai-review-panel`, `ai-review.test.ts`, `use-ai-review`) | 43 | Logic cache theo ngôn ngữ đáng test, nhưng đây là tính năng phụ |
| Tài khoản, khoá tài khoản, phiên (`account-*`, `accounts`, `admin-management`) | 43 | Hợp lý: bảo mật |
| Helper, i18n, breadcrumbs (`languages`, `submission-status`, `i18n`, 3 file breadcrumbs, `validate-field-form`, `orphan-jsdoc`) | 51 | Phần lớn là hàm ánh xạ đơn giản |
| Làm bài của sinh viên (`code-editor`, `check-answer-panel`, `grading-result-panel`) | 22 | Hơi mỏng so với tầm quan trọng |
| Giảng viên (`course-grades-table`, `course-students-table`, `problem-bank-picker`) | 15 | Mỏng: bảng điểm chỉ 2 test |
| Khác (dashboard sinh viên, `api.test`) | 16 | |

Tính năng phụ (AI review) và helper hiển thị có nhiều test hơn toàn bộ phần làm bài và chấm điểm cộng lại.

---

## 2. Quy trình tham khảo

### 2.1. Các mô hình thường gặp

- **Test Pyramid** (Mike Cohn; Martin Fowler; Google). Nhiều unit test nhanh ở đáy, ít integration test hơn ở giữa, rất ít E2E ở đỉnh. Hai nguyên tắc cốt lõi: test ở nhiều mức chi tiết khác nhau, và càng lên cao thì càng ít test. Tỉ lệ hay được nhắc là khoảng 70/20/10 (unit/integration/E2E). Google gọi đây là "điểm khởi đầu tốt", mỗi nhóm tự điều chỉnh, không phải con số bắt buộc.
- **Testing Trophy / Honeycomb.** Đẩy trọng tâm sang integration test, hay gặp ở dự án frontend hoặc microservice. Nhiều tranh luận giữa Pyramid và Trophy thực ra chỉ do mỗi bên định nghĩa "unit test" khác nhau.
- **Risk-based testing.** Xếp ưu tiên theo *mức thiệt hại nếu lỗi × khả năng xảy ra lỗi*. Luồng lõi (thanh toán, xác thực, tích hợp bên thứ ba) được test sâu; phần CRUD và giao diện thuần được test mỏng. Không chạy theo % coverage. Lỗi hay gặp được nhắc nhiều nhất: dồn công sức vào màn hình ít giá trị, trong khi luồng lõi chỉ được test qua loa.

### 2.2. Quy trình chọn: Test Pyramid + Risk-based testing

Đây là cách kết hợp phổ biến nhất trong doanh nghiệp: Pyramid quyết định **viết test ở tầng nào**, risk-based quyết định **test kỹ module nào**. Cách này hợp với dự án:

- Có lõi nghiệp vụ rõ ràng: chấm bài và tính điểm. Sai ở đây là sai điểm của sinh viên.
- Nhóm nhỏ, thời gian có hạn: cần chọn chỗ đầu tư thay vì test đều mọi thứ.
- Đã có nền unit/integration tốt; thiếu chủ yếu ở đỉnh tháp (E2E tự động) và ở đúng các module rủi ro cao.

Áp dụng vào dự án:

| Tầng | Mục tiêu | Dùng cho |
|---|---|---|
| Unit | Nhanh, phủ kín các nhánh logic phức tạp | Harness, tính điểm, phân quyền, token, khoá đăng nhập, import Excel |
| Integration | Kiểm tra API + DB + phân quyền ghép lại đúng | Mỗi luồng nghiệp vụ chính có ít nhất 1 test qua HTTP; một job chạy trên PostgreSQL thật |
| E2E | Ít, ổn định, chạy trước demo/release | 6 luồng ở mục 5 |

---

## 3. Phân tầng rủi ro module

### P0: test kỹ (unit phủ kín nhánh + integration + E2E)

| Vùng | File chính | Vì sao |
|---|---|---|
| Chấm bài | `submissions/judge0/service.py`, `harness.py`, `judge0_client.py`, `grading_queue.py` | Sai là sai điểm hàng loạt; nhiều ngôn ngữ, nhiều trạng thái Judge0; có rủi ro lộ testcase ẩn |
| Tính điểm | `courses/grade_service.py`, `export_course_grades` trong `courses/service.py` | Điểm trên web và file xlsx phải khớp nhau |
| Xác thực, phiên | `auth/service.py`, `auth/login_throttle.py`, `core/dependencies.py`, `core/security/tokens.py` | Bảo mật: mật khẩu tạm, khoá tài khoản, thu hồi phiên |
| Phân quyền theo dữ liệu | `courses/access.py` | Sinh viên/giảng viên không được xem dữ liệu của người khác |
| Nộp bài, ghi đè điểm | `submissions/service.py`, `submissions/student_service.py` | Luồng chính của sinh viên và giảng viên |

### P1: test vừa (case chính + các biên quan trọng)

- `problems`, `testcases`: import đề, `validate_starter_codes`, testcase mẫu/ẩn.
- `lessons`, `courses`: mốc thời gian mở/đóng bài, bài nào sinh viên được thấy.
- `students`: import danh sách lớp từ Excel.
- `enrollments`; giới hạn lượt của `ai_review`.

### P2: test mỏng (1 happy path + 1 lỗi chính, không viết thêm)

- CRUD `classrooms`, các schema Pydantic, đọc cấu hình môi trường, khai báo index của model.
- Frontend: breadcrumbs, i18n, helper hiển thị thuần.

---

## 4. Test chết và test loãng

### 4.1. Test chết (pytest không chạy, nên xoá)

| File | Lý do |
|---|---|
| `backend/tests/e2e/flows/test_live_api_flow_main_legacy.py` | Script có `main()`, không có hàm `test_`; gần như trùng file bên dưới |
| `backend/tests/e2e/flows/test_live_api_flow.py` | Script có `main()`, không có hàm `test_`. Chuyển các kịch bản phân quyền trong đó thành integration test thật (mục 5.1), rồi xoá |
| `backend/tests/integration/api/test_edge_cases_main_legacy.py` | 275 dòng, script có `main()`, không có test nào được chạy |

### 4.2. Test loãng: gộp hoặc bỏ, không viết thêm

**Backend**

| File | Số test | Nên làm |
|---|---:|---|
| `tests/unit/modules/classrooms/test_classroom_schema.py` | 99 | Gộp các cặp test đang kiểm tra cùng một luật validate hai lần, qua `parse_class_id` và qua `CreateClassRequest`. Mỗi cặp chỉ giữ một: `accepts/rejects_real/invalid_departments`, `empty_raises`, `too_long`, `exactly_max_length`. Ước tính còn khoảng 35 test. |
| `tests/integration/api/test_classrooms.py` | 61 | Mỗi endpoint (create, list, get, list students, update, delete) đang lặp lại cả nhóm `*_requires_login` và `student_and_unknown_role_cannot_*`. Gộp thành một test parametrize "endpoint × role". Bỏ các test 404/409 đã có ở unit service (`not_found`, `duplicate`, `with_students`). Ước tính còn khoảng 15 test. |
| `tests/unit/modules/classrooms/test_classroom_service.py` | 27 | Bỏ các test race condition cho CRUD mã lớp: `race_on_commit`, `student_added_after_count`, `new_code_created_concurrently`, `student_added_to_old_class_midway`, `delete_integrity_error_rolls_back`. Màn hình admin dùng rất ít, không cần kiểm tra chạy song song. |
| `tests/unit/models/test_indexes.py` | 14 | Bỏ cả file: chỉ kiểm tra model có khai báo index và index có được tạo. Alembic đã quản lý việc này. |
| `tests/unit/core/test_config.py` | 9 | Gộp còn 1–2 test cho thứ tự ưu tiên giữa các biến môi trường. |
| `tests/unit/modules/auth/test_token.py` | 2 | Bỏ `test_access_token_lifetime_is_15_minutes` và `test_refresh_token_lifetime_is_7_days` (kiểm tra lại hằng số). Các test bảo mật còn lại giữ nguyên. |
| `tests/unit/modules/users/test_user_schemas.py` | 13 | Gộp thành 1–2 test parametrize "dữ liệu sai → lỗi". |

**Frontend**

| File | Nên làm |
|---|---|
| `admin-breadcrumbs.test.ts`, `teacher-breadcrumbs.test.ts`, `student-breadcrumbs.test.ts` (11 test) | Gộp thành một file, khoảng 4 test |
| `src/lib/i18n/i18n.test.tsx` (13 test) | Giữ test "mọi key có đủ 2 ngôn ngữ" và test thay `{name}`. Bỏ các test "default locale là vi", `isLocale` và đồng bộ thuộc tính `lang`. |
| `src/test/orphan-jsdoc.test.ts` | Chuyển thành rule ESLint |
| `src/components/student/ai-review-panel.test.tsx` (34 test) | Không viết thêm. Có thể gộp các test chỉ kiểm tra hiển thị nhãn hoặc nội dung. |

**Không coi là loãng:** `tests/unit/modules/users/test_user_lock.py` (35 test) và `tests/unit/modules/auth/test_login_security.py` (37 test). Đây là bảo mật: ma trận khoá/mở khoá giữa admin và giảng viên, race condition khi khoá. Giữ nguyên.

**Quy tắc cho PR mới:** không viết test cho getter, schema, hằng số, cấu hình trừ khi có logic rẽ nhánh. Mỗi test mới nên trả lời được câu hỏi "nếu test này fail thì người dùng bị ảnh hưởng gì?".

---

## 5. Test cần thêm

### 5.1. Unit / integration theo module

Kiểm tra ngày 04/12/2026: integration test hiện **chưa gọi** route nộp bài, chạy thử, CRUD buổi học và CRUD testcase nào.

#### P0: chấm bài, nộp bài

**`submissions/judge0/harness.py`** → thêm vào `tests/unit/modules/submissions/test_harness.py`:

- `_parse_cpp_signature`, `_parse_c_signature`: tham số mảng, con trỏ, `vector<int>`, nhiều tham số, có `const` hoặc `&`, sai tên hàm, starter code không có hàm.
- `build_cpp_function_source`, `build_c_function_source`: code sinh ra gọi hàm trước khi in marker, xử lý được tham số mảng kèm kích thước.
- `_c_type_kind`: bảng các kiểu dữ liệu, gồm cả kiểu không hỗ trợ.
- `validate_starter_codes`: starter code thiếu hàm, sai tên hàm, ngôn ngữ không hỗ trợ.

**`submissions/judge0/service.py`** → `tests/unit/modules/submissions/`:

- `_overall_status` với các tổ hợp trạng thái testcase.
- Sinh viên chạy thử (`run`) chỉ dùng testcase mẫu.
- `_get_student_problem` chặn bài chưa mở hoặc đã đóng.

**`submissions/judge0/grading_queue.py`**:

- `start` khôi phục các bài còn `pending` khi khởi động.
- `enqueue` có `delay_seconds`.

**API nộp bài** → `tests/integration/api/test_submissions.py` (hiện chỉ có 3 test regrade). Giả lập Judge0 bằng `monkeypatch` như `tests/unit/modules/submissions/test_grade_submission_deleted.py`:

- `POST .../submissions`: nộp bài → chấm → `GET /submissions/{id}` trả kết quả từng testcase và điểm.
- Nộp khi bài chưa mở, đã hết hạn, hoặc khi sinh viên không thuộc lớp → bị chặn.
- `POST .../run` chỉ chạy testcase mẫu, không lưu bài nộp.
- `PATCH /submissions/{id}`: giảng viên ghi đè điểm; sinh viên hoặc giảng viên khác bị 403/404.
- `get_visible_submission`: sinh viên không xem được bài của người khác.

#### P0: tính điểm, phân quyền

**`courses/grade_service.py`, `export_course_grades`** (PR 76 đã thêm một phần):

- Integration: bảng điểm trả qua API khớp từng ô trong file xlsx.
- Ghi đè điểm làm thay đổi điểm buổi và điểm tổng.

**`courses/access.py`** (4 hàm, chưa có test trực tiếp) → thêm `tests/unit/modules/courses/test_access.py`:

- Ma trận parametrize "vai trò × chủ sở hữu" cho `get_viewable_course`, `get_manageable_course`, `get_lesson_in_course`, `get_problem_in_lesson`.
- Trường hợp bài thuộc buổi khác, buổi thuộc lớp khác.

#### P1

**`problems/service.py`**, chưa có test cho:

- `create_lesson_problem`
- `delete_bank_problem`
- `sync_problem_schedule` (đồng bộ thời gian bài theo buổi)
- `assert_can_copy_problems`
- `refresh_assignment_count`

**`testcases/service.py`** (19 test, mật độ thấp nhất):

- Thêm, sửa, xoá testcase thì `total_number_testcase` được cập nhật.
- Upload testcase lỗi định dạng.
- Đổi testcase mẫu thành ẩn.
- Integration cho `POST/PUT/DELETE /problems/{id}/testcases`.

**`lessons`** → integration:

- Tạo, sửa, xoá buổi; `reorder`; nhân bản buổi.
- Sinh viên không thấy bài chưa mở (`problem.start_datetime`).

**Hạ tầng:** đã có job CI `backend-postgres` chạy integration trên PostgreSQL thật.

#### Frontend

- `src/components/teacher/course-grades-table.test.tsx` (hiện 2 test): hiển thị `session_totals` và `overall_score` từ backend, dấu `*` cho điểm ghi đè, ô chưa nộp tô đỏ, lưu điểm ghi đè xong thì refetch.
- Trang chấm bài của giảng viên `teacher/submissions/[id]`: hiển thị kết quả, ghi đè điểm, `returnTo` an toàn.
- Trang làm bài của sinh viên: nộp bài → trạng thái `pending` → kết quả; khoá nút khi bài đã đóng.
- Route guard: tài khoản phải đổi mật khẩu luôn bị đưa về `/change-password` (PR 76 đã có test).

### 5.2. Luồng E2E bắt buộc

Ít nhưng ổn định; chạy trước mỗi lần demo hoặc release:

1. **Sinh viên:** đăng nhập bằng mật khẩu tạm → bắt buộc đổi mật khẩu → làm bài sai → làm bài đúng → xem kết quả và điểm.
2. **Giảng viên:** tạo lớp học phần → import sinh viên → tạo buổi và bài (chấm theo chữ ký hàm) → xem bảng điểm → ghi đè điểm → xuất xlsx.
3. **Máy chấm:** chấm đủ các ngôn ngữ trên Judge0 thật (`live_judge_check`).
4. **Admin:** tạo giảng viên → reset mật khẩu → khoá tài khoản → phiên cũ bị thu hồi.
5. **Phân quyền chéo (qua API):** sinh viên không xem được bài của người khác; giảng viên không xem được lớp của người khác.
6. **AI review:** chỉ bài đúng mới có nút; hết lượt thì bị chặn.

Các luồng 1, 2, 4, 5 có thêm một bộ kiểm thử giao diện bằng Selenium (Python + pytest, Page Object Model) ở `tools/selenium-tests/`. Bộ này có 54 test case, chạy được trên Chrome/Firefox/Edge và xuất báo cáo HTML kèm báo cáo test case Excel `TestReport_<ngày>_<giờ>.xlsx`. Chạy bằng `tools/selenium-tests/run-tests.bat` (hoặc `.ps1`, `.sh`); chi tiết xem `tools/selenium-tests/README.md`.

Tự động hoá hiện tại: Playwright chạy mỗi đêm luồng 2, 4, 5; Selenium chạy mỗi đêm luồng 1, 2, 4, 5. Luồng 3 (`frontend/e2e/student/judge-languages.spec.ts`) và 6 (`frontend/e2e/ai-review`) đã có kịch bản nhưng chạy tay. Khu luyện tập chưa có E2E trên trình duyệt.

Nguyên tắc:

- Mỗi kịch bản **tự tạo dữ liệu riêng**, không phụ thuộc dữ liệu có sẵn.
- Chạy bằng workflow riêng (chạy tay hoặc theo lịch đêm), không chặn PR.

### 5.3. Khu luyện tập

Rủi ro chính: ảnh hưởng điểm môn học, lộ testcase ẩn, mất tiến độ, và sai khi chạy đồng thời.

| Kiểm tra | File (trong `backend/tests/`) |
|---|---|
| Luồng ghép qua API thật, Judge0 giả lập: Admin công bố chặng → sinh viên giải 5/6 bài → chặng sau mở → bảng điểm và file Excel của lớp không đổi; giải bản sao trên lớp thì lộ trình tăng | `integration/api/test_practice_flow.py` |
| Ma trận endpoint × vai trò, so với tập route thật | `integration/api/test_practice_access.py` |
| Từng endpoint | `integration/api/test_practice_roadmap.py`, `test_practice_submissions.py`, `test_admin_roadmap.py` |
| Luật qua chặng, bù tiến độ | `unit/modules/practice/` |
| Migration và nạp dữ liệu cũ | `unit/migrations/test_practice_backfill.py`, `integration/postgres/test_practice_migration_postgres.py` |
| Khoá dòng và chạy đồng thời | `integration/postgres/test_practice_*_postgres.py`, `test_admin_roadmap_postgres.py` |

Đã chạy trên Judge0 thật với đủ 5 ngôn ngữ và đã đo tải một lần trên máy dev (30 sinh viên nộp bài lớp cùng lúc): thêm 30 người luyện tập thì thời gian chờ trung vị của bài lớp tăng từ 13 lên 19 giây, p95 từ 23 lên 33 giây. Còn thiếu: E2E tự động trên trình duyệt và đo tải trên máy chủ thật.

---

## 6. Lộ trình

| Giai đoạn | Việc | Kết quả mong muốn |
|---|---|---|
| 1. Dọn | Xoá test chết (mục 4.1), gộp test loãng (mục 4.2) | Ít test hơn, thời gian chạy pytest giảm, không mất kiểm tra quan trọng |
| 2. Lấp P0 | Mục 5.1 | Mật độ test của `submissions` và `testcases` tăng; harness C/C++ có test |
| 3. E2E tự động | Mục 5.2 | 6 luồng chạy được bằng một lệnh và trong job CI riêng |

Chỉ số theo dõi:

- Thời gian chạy `pytest` (hiện khoảng 5,5 phút).
- Số luồng E2E chạy tự động (hiện 4/6: thiếu luồng 3 và 6).
- Tỉ lệ test thuộc module P0 trên tổng số test.
- Số lỗi production thuộc module P0 sau mỗi đợt release.

---

## 7. Phân công (2 thành viên)

Chia theo hai mảng nghiệp vụ. Mỗi người làm trọn một mảng trên nhánh riêng, mỗi file chỉ một người sửa, nên khi mở PR vào `develop` không bị conflict.

### Thành viên A: Đề bài → Chấm bài → Kết quả của sinh viên

Nhánh: `test/grading-pipeline`

| Task | Nội dung | File A sở hữu |
|---|---|---|
| **A1. Test đề bài và testcase** | Test cho `problems/service.py` (`create_lesson_problem`, `delete_bank_problem`, `sync_problem_schedule`, `assert_can_copy_problems`, `refresh_assignment_count`) và `testcases` (cập nhật số testcase, upload lỗi định dạng, integration CRUD testcase) | `tests/unit/modules/problems/*`, `tests/unit/modules/testcases/*`, file mới `tests/integration/api/test_testcases.py`, fixture `problem_fixtures.py`, `testcase_fixtures.py` |
| **A2. Test máy chấm** | Harness C/C++ và `validate_starter_codes`, `judge0/service` (`_overall_status`, `run`, chặn bài chưa mở hoặc đã đóng), `grading_queue`; gộp `test_config.py` (cấu hình Judge0) | `tests/unit/modules/submissions/*`, `tests/unit/modules/judge0/*`, `tests/unit/core/test_config.py` |
| **A3. Test luồng nộp bài qua API** | Nộp → chấm (Judge0 giả lập) → kết quả; các trường hợp bị chặn; chạy thử; sinh viên không xem được bài của người khác | `tests/integration/api/test_submissions.py`, fixture `submission_fixtures.py` |
| **A4. Frontend và E2E phía sinh viên** | Test trang làm bài; thu gọn `ai-review-panel.test.tsx`; E2E luồng 1 (sinh viên), 3 (máy chấm), 6 (AI review); xoá `ui-test-student.mjs` và `ui-test-ai-review.mjs` | `frontend/src/components/student/*`, `frontend/e2e/student/*`, `frontend/e2e/ai-review/*` |

### Thành viên B: Lớp học, điểm, tài khoản, phân quyền

Nhánh: `test/course-grades-access`

| Task | Nội dung | File B sở hữu |
|---|---|---|
| **B1. Dọn test chết và test loãng** | Xoá 3 file test chết (mục 4.1). Gộp test classrooms (3 file), `test_indexes.py`, 2 test thời hạn token, `test_user_schemas.py`. Frontend: gộp breadcrumbs, thu gọn i18n, chuyển `orphan-jsdoc` thành rule ESLint | `tests/e2e/`, `tests/integration/api/test_edge_cases_main_legacy.py`, các file test của `classrooms`, `users`, `auth`, `models`; `frontend/src/lib/helpers/*breadcrumbs*`, `lib/i18n`, `src/test/orphan-jsdoc.test.ts`, cấu hình ESLint |
| **B2. Test điểm, phân quyền và buổi học** | `courses/access.py` (ma trận quyền); bảng điểm qua API khớp xlsx; ghi đè điểm làm đổi điểm buổi và điểm tổng; integration CRUD buổi học, `reorder`, nhân bản | `tests/unit/modules/courses/*`, `tests/unit/modules/lessons/*`, file mới `tests/integration/api/test_lessons.py`, `test_grades.py`; fixture `course_fixtures.py`, `lesson_fixtures.py` |
| **B3. Frontend phía giảng viên** | `course-grades-table.test.tsx`; test trang chấm bài `teacher/submissions/[id]` | `frontend/src/components/teacher/*`, `frontend/src/app/(dashboard)/teacher/*` |
| **B4. Hạ tầng test và E2E phía quản lý** | Cài `@playwright/test` (`package.json`, `playwright.config.ts`, bỏ các npm script `test:ui*` cũ); tạo workflow `e2e.yaml`; thêm job PostgreSQL vào `ci.yaml`; E2E luồng 2 (giảng viên), 4 (admin), 5 (phân quyền); xoá `ui-test-admin.mjs` và `e2e-create-and-solve.mjs` | `frontend/package.json`, `playwright.config.ts`, `.github/workflows/*`, `frontend/e2e/teacher/*`, `frontend/e2e/admin/*` |

### Quy tắc tránh conflict

1. **Mỗi file chỉ một người sửa**, theo cột "File sở hữu". Fixture mới viết vào file fixture của mình. Không sửa `tests/conftest.py`, `api_fixtures.py`, `user_fixtures.py`; nếu bắt buộc phải sửa thì để B làm và báo A.
2. **`package.json`, cấu hình Playwright và `.github/workflows/` chỉ B sửa.** B mở một PR nhỏ cho phần hạ tầng (đầu task B4) và merge vào `develop` trước. A rebase lên `develop` rồi mới viết E2E (task A4).
3. **Merge PR 76 trước khi bắt đầu.** PR đó đang sửa `test_grade_service.py`, `test_lesson_detail_queries.py` và `conftest.py`. Cả hai tạo nhánh từ `develop` sau khi PR 76 đã merge.
4. **Không sửa tài liệu này trong các PR test.** B cập nhật số liệu một lần ở cuối.
5. Mỗi người mở PR theo từng task lớn: A1 → A2 → A3 → A4 và B1 → B2 → B3 → B4. Sau mỗi PR được merge, rebase nhánh của mình lên `develop`.

### Thứ tự gợi ý

| Giai đoạn | A | B |
|---|---|---|
| 1 | A1, A2 | B1, phần hạ tầng của B4 (merge sớm) |
| 2 | A3 | B2 |
| 3 | A4 (sau khi hạ tầng của B đã vào `develop`) | B3, phần E2E còn lại của B4 |

---

## Nguồn tham khảo

- Martin Fowler, [Test Pyramid](https://martinfowler.com/bliki/TestPyramid.html).
- Google Testing Blog, [Just Say No to More End-to-End Tests](https://testing.googleblog.com/2015/04/just-say-no-to-more-end-to-end-tests.html) (2015).
- Google Testing Blog, [Fixing a Test Hourglass](https://testing.googleblog.com/2020/11/fixing-test-hourglass.html) (2020).
- Google Testing Blog, [How Much Testing is Enough?](https://testing.googleblog.com/2021/06/how-much-testing-is-enough.html) (2021).
- web.dev, [Pyramid or Crab? Find a testing strategy that fits](https://web.dev/articles/ta-strategies).
- Smashing Magazine, [Long Live The Test Pyramid](https://www.smashingmagazine.com/2023/09/long-live-test-pyramid/) (2023).
- TestDevLab, [Risk-based testing prioritization guide](https://www.testdevlab.com/blog/risk-based-testing-prioritization-guide).
- Tricentis, [Risk-based testing](https://www.tricentis.com/learn/risk-based-testing).
