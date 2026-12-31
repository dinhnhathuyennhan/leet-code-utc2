# Kế hoạch triển khai giai đoạn 1: lộ trình luyện tập

> **Cho agent:** các task chạy song song theo mục "Cách chạy". Theo dõi tiến độ bằng checkbox.

**Mục tiêu:** sinh viên tự luyện bằng bài ngân hàng theo lộ trình nhiều chặng; Admin quản lý lộ trình.

**Kiến trúc:** module mới `app/modules/practice` chứa toàn bộ luật luyện tập. Bài nộp luyện tập là `Submission` trỏ vào bài ngân hàng, dùng lại máy chấm nhưng chạy ở hàng đợi riêng. Tiến độ được ghi sau khi kết quả chấm đã lưu, và luôn tính lại được từ dữ liệu gốc.

**Công nghệ:** FastAPI, SQLModel, Alembic, PostgreSQL 17 (test chạy SQLite), Next.js 16, TanStack Query, Vitest.

**Thiết kế:** [practice-roadmap.md](practice-roadmap.md). Agent phải đọc cả hai file.

## Ràng buộc chung

- Lỗi nghiệp vụ kế thừa `AppError`; router không `try/except`. Phân quyền bằng `require_role` (whitelist).
- Mọi endpoint `/practice/*` chỉ nhận bài có `lesson_id IS NULL`, còn lại 404.
- Không trả testcase ẩn. `complexity` là `null` tới khi sinh viên đã giải.
- Hoàn thành chặng: đúng ≥ 80% bài bắt buộc (làm tròn lên) và ≥ 2 bài `apply`. Vượt chặng: đúng ≥ 3 bài `apply`.
- Công bố chặng: ≥ 3 `practice`, ≥ 3 `apply`, mọi bài có testcase và bật luyện tập, bài đọc tiếng Việt và tiếng Anh không rỗng.
- Bài nộp trên lớp, bảng điểm và luật sửa bài trong buổi học không đổi.
- Chữ trên giao diện có cả tiếng Việt và tiếng Anh. JSDoc và comment viết tiếng Việt như code hiện có.
- Commit message tiếng Anh, conventional commit, không có dòng attribution.
- Route mới phải có test. Trước khi báo xong: `ruff check .` và pytest (backend), hoặc `npm run lint`, `npx tsc --noEmit`, `npm test` (frontend).

## Cách chạy

```
Đợt 1   T1 nền ───────────────┐        N1, N2 nội dung (chạy từ đầu)
                              ▼
Đợt 2   A: T2 → T3    B: T4 → T5    C1: T6    C2: T7    D: T8 → T9 + T10
                              ▼
Đợt 3   T11 ghép, docs → review cả nhánh → PR backend → PR frontend
```

- Nhánh backend `feature/practice-roadmap` tách từ `develop`, commit đầu tiên là hai file thiết kế và kế hoạch. Nhánh frontend `feature/practice-roadmap-ui` tách từ nhánh backend sau T1. Khi T2–T7 xong thì gộp nhánh backend vào nhánh frontend rồi mới làm T11.
- **Đường găng: T1 → T2 → T3 và T5.** T2 được ưu tiên review và gộp trước. T4 không cần chờ T2. T9 và T10 chạy cùng lúc sau khi T8 gộp.
- Review làm đổi schema của T1 thì người điều phối báo ngay cho luồng D.
- Mỗi task chạy trong worktree riêng. Task đạt review thì người điều phối gộp vào nhánh chung; luồng khác lấy bản mới trước khi bắt đầu task kế.
- Mỗi task xong có một agent **khác** review ngay. Tối đa 3 vòng sửa, quá thì dừng để hỏi.
- Tối đa 6 agent làm cùng lúc, reviewer không tính. Agent chỉ chạy test liên quan; chỉ người điều phối chạy toàn bộ test, sau mỗi lần gộp.
- **Không bao giờ để test chạm DB thật.** Mọi lệnh pytest của agent đặt sẵn biến giả: `DB_SERVER=127.0.0.1 DB_PORT=1 DB_USER=x DB_PASSWORD=x DB_NAME=x`. Biến đặt sẵn không bị `.env` ghi đè.
- Worktree không có các file bị gitignore. Prompt giao việc phải ghi đường dẫn tuyệt đối tới file quy tắc dự án, và nhắc rằng graphify chạy ở thư mục gốc nên chỉ phản ánh code cũ.
- Backend: dùng `backend/.venv/Scripts/python.exe` của thư mục gốc, chạy trong `backend/` của worktree. Frontend: mỗi worktree tự chạy `npm ci --legacy-peer-deps`, không nối tới `node_modules` gốc.
- Không push, không mở PR, không merge vào `develop` nếu người dùng chưa đồng ý.

### File thuộc về ai

Chỉ chủ file được sửa. Cần đổi file của luồng khác thì báo người điều phối.

| Chủ | File |
|---|---|
| T1 | `models/entities.py`, `models/__init__.py`, migration, `api/practice.py`, `api/admin_roadmap.py`, `api/router.py`, `modules/practice/schemas.py`, `core/config.py`, `.env.example`, `deploy/.env.prod.example`, `ci.yaml`, `builders.py`, và phần khai báo field mới trong `modules/problems/schemas.py` |
| A | `modules/practice/progress.py`, `modules/practice/roadmap_service.py` |
| B | `modules/submissions/judge0/service.py`, `grading_queue.py`, `modules/practice/submission_service.py` |
| C1 | `modules/practice/admin_service.py` |
| C2 | `modules/problems/*`, `modules/testcases/service.py`, `modules/ai_review/service.py`, `backend/tools/clear_problems.py` |
| D | `frontend/**` |
| N | `content/roadmap/**` |
| T11 | `docs/**`, `tools/jmeter/**` |

Trong D, T8 sở hữu mọi file dùng chung: `package.json`, `package-lock.json`, `dictionary.ts`, `messages/practice.ts`, `messages/admin-roadmap.ts`, `navigation.ts`, `breadcrumbs.ts`, `frontend/src/test/mocks/handlers.ts`, `lib/types/**`, `lib/api/**`. T9 chỉ thêm chữ vào `messages/practice.ts`, T10 chỉ thêm vào `messages/admin-roadmap.ts`.

## Dễ sai nhất

Năm tình huống người dùng thật dễ gặp, test nằm trong task ghi ở cuối dòng.

1. Sinh viên đã giải hết bài của một chặng trước khi chặng mở: chặng phải tự qua (T2).
2. Mở thẳng link bài ở chặng 1 khi chưa từng vào trang lộ trình: phải làm được bài (T5).
3. Admin xoá cưỡng bức khoá học có bài đã giải: phải xoá được (T1).
4. Ghi tiến độ bị lỗi: kết quả chấm vẫn hiện đúng, tiến độ được bù ở lần mở sau (T4, T2).
5. Admin thêm testcase vào bài đã có người giải: bài cũ vẫn là đã giải, AI review vẫn dùng được (T7).

---

## Task 1: Nền dữ liệu và khung API

**File:** như bảng trên, thêm `modules/practice/{__init__,progress,roadmap_service,submission_service,admin_service}.py` (khung), `tests/unit/modules/practice/test_models.py`, `tests/unit/migrations/test_practice_backfill.py`, `tests/integration/api/test_practice_access.py`.

**Tạo ra cho task khác:**

Model:

```python
class RoadmapStage:    # roadmap_stage
    stage_id: int | None; position: int
    title_vi: str; title_en: str; summary_vi: str = ""; summary_en: str = ""
    reading_vi: str = ""; reading_en: str = ""
    status: str = "draft"                       # draft | published
class RoadmapItem:     # roadmap_item, PK item_id, unique problem_id
    stage_id: int      # FK CASCADE
    problem_id: int    # FK RESTRICT
    section: str       # practice | apply | challenge
    position: int
class ProblemSolve:    # problem_solve, PK (student_id, problem_id), FK problem CASCADE
    first_solved_at: datetime; counts_for_streak: bool = True
class StudentStage:    # student_stage, PK (student_id, stage_id), FK stage CASCADE
    unlocked_at: datetime; passed_at: datetime | None; passed_via: str | None  # completed | skipped
# Cột mới
Problem.source_problem_id: int | None           # FK problem SET NULL, có index
Problem.practice_enabled: bool = True           # server_default true
Problem.testcases_updated_at: datetime | None
Submission.total_testcases: int | None
Submission.queued_at: datetime | None
```

Khung service, thân hàm `raise NotImplementedError`, riêng `record_accepted` là no-op có log vì T4 gọi nó trước khi T2 gộp. `practice/__init__.py` để trống để tránh import vòng.

```python
# progress.py (A)
def record_accepted(submission_id: int, bind: Engine) -> None: ...   # tự mở Session(bind), không bao giờ raise
def sync_progress(session: Session, student_id: UUID) -> None: ...
def recompute_stages(session: Session, student_id: UUID) -> None: ...
def unlocked_stage_ids(session: Session, student_id: UUID) -> set[int]: ...
def solved_problem_ids(session: Session, student_id: UUID) -> set[int]: ...
# roadmap_service.py (A)
def get_roadmap(session, current_user) -> RoadmapResponse: ...
def get_stage(session, stage_id: int, current_user) -> StageDetailResponse: ...
# submission_service.py (B)
def get_problem(session, problem_id: int, current_user) -> PracticeProblemResponse: ...
def run(session, problem_id: int, data: CodeRequest, current_user) -> RunResponse: ...
def submit(session, problem_id: int, data: CodeRequest, current_user) -> Submission: ...
def list_submissions(session, current_user, *, problem_id: int | None, page: int, page_size: int) -> PracticeSubmissionListResponse: ...
def get_submission(session, submission_id: int, current_user) -> PracticeSubmissionDetailResponse: ...
def regrade(session, submission_id: int, current_user) -> Submission: ...
def rejudge_failed(session, problem_id: int) -> RejudgeResponse: ...
# submit, regrade, rejudge_failed tự commit rồi tự enqueue(practice=True); router không enqueue
# admin_service.py (C1)
def list_stages(session) -> list[AdminStageResponse]: ...
def create_stage(session, data: StageCreateRequest) -> AdminStageResponse: ...
def update_stage(session, stage_id: int, data: StageUpdateRequest) -> AdminStageResponse: ...
def delete_stage(session, stage_id: int) -> None: ...
def replace_items(session, stage_id: int, data: StageItemsRequest) -> AdminStageResponse: ...
def reorder_stages(session, data: StageReorderRequest) -> list[AdminStageResponse]: ...
def publish_stage(session, stage_id: int) -> AdminStageResponse: ...
def unpublish_stage(session, stage_id: int) -> AdminStageResponse: ...
def get_health(session) -> RoadmapHealthResponse: ...
```

Schema (`modules/practice/schemas.py`), là hợp đồng mà frontend làm theo:

```python
StageStatus = Literal["locked", "unlocked", "passed"]
class RoadmapStageSummary:   stage_id; position; title_vi; title_en; summary_vi; summary_en; status: StageStatus
                             passed_via: str | None; required_total: int; required_solved: int; apply_solved: int
class RoadmapResponse:       stages: list[RoadmapStageSummary]; current_stage_id: int | None
class StageProblem:          problem_id; title; level; section; solved: bool; tags: list[TagResponse]
class StageDetailResponse(RoadmapStageSummary):  reading_vi; reading_en; problems: list[StageProblem]
class PracticeProblemResponse:  id; title; description; constraints; level; hint: str | None; complexity: str | None
                             time_limit_seconds; total_number_testcase; tags; starter_codes: dict[str, str]
                             supported_languages: list[str]; testcases: list[ProblemTestcaseResponse]
                             stage_id: int | None; solved: bool
class PracticeSubmissionItem:   id; problem_id; problem_title; language; status; passed_count; total_testcases; submitted_datetime
class PracticeSubmissionListResponse:  items; total; page; page_size
class PracticeSubmissionDetailResponse(PracticeSubmissionItem):  submitted_code; compile_output: str | None
                             testcases: list[StudentSubmissionTestcaseResponse]; testcase_results: list[TestcaseResultResponse]
                             testcases_changed: bool
class StageCreateRequest:    title_vi; title_en (1..255, không rỗng); summary_vi/en = ""; reading_vi/en = ""
class StageUpdateRequest:    mọi field tuỳ chọn; gửi null cho title thì 422
class StageItemInput:        problem_id: int; section: Literal["practice", "apply", "challenge"]
class StageItemsRequest:     items: list[StageItemInput]        # thứ tự trong list là position; trùng problem_id thì 422
class StageReorderRequest:   order: list[int]
class AdminStageItem:        problem_id; title; level; section; practice_enabled: bool; total_number_testcase: int
class AdminStageResponse:    stage_id; position; title/summary/reading vi+en; status; items: list[AdminStageItem]
                             publish_issues: list[PublishIssue] # rỗng = công bố được
class PublishIssue:          code: Literal["MISSING_PRACTICE", "MISSING_APPLY", "MISSING_READING_VI", "MISSING_READING_EN",
                                           "PROBLEM_DISABLED", "PROBLEM_NO_TESTCASE"]
                             current: int | None; required: int | None; problem_id: int | None   # giao diện tự dịch theo code
class RoadmapHealthResponse: stages: list[{stage_id, title_vi, title_en, publish_issues}]
                             low_problem_students: int; eligible_problems: int
class RejudgeResponse:       queued: int
```

Field mới trong `modules/problems/schemas.py` (T1 khai báo, T7 điền logic): `ProblemDetailResponse` và item của `ProblemListResponse` có `practice_enabled: bool | None = None` và `in_roadmap: bool | None = None`, **trả `null` cho sinh viên**; `ProblemUpdateRequest` có `practice_enabled: bool | None = None`, gửi `null` là giữ nguyên.

Router khai báo đủ endpoint ở mục 9 của thiết kế, trừ `GET /practice/today`. `api/practice.py` dùng `Role.STUDENT`; `api/admin_roadmap.py` dùng `Role.ADMIN`, gồm cả `POST /admin/practice/problems/{problem_id}/rejudge`. `submit` và `regrade` trả 202 với `SubmitAcceptedResponse`; tạo chặng 201; xoá 204. `PATCH .../stages/reorder` khai báo trước `PATCH .../stages/{stage_id}`.

Config: `PRACTICE_GRADING_WORKERS` (1), `PRACTICE_RUN_CONCURRENCY` (4), cả hai tối thiểu 1.

Builder: `make_stage(session, position, *, status="published", **overrides)`, `make_stage_item(session, stage, problem, section, position=0)`, `make_solve(session, student, problem, at=...)`. `make_submission` nhận thêm `**overrides`.

- [ ] **Bước 1:** Viết test model dùng `fk_session`:
  - `test_deleting_problem_cascades_solves`, `test_deleting_problem_in_stage_is_rejected` (IntegrityError), `test_problem_belongs_to_one_stage_only`, `test_deleting_bank_problem_clears_source_of_copies`
  - `test_force_delete_course_with_solved_problem_succeeds`: gọi `delete_course(..., force=True)` khi có `ProblemSolve` trỏ vào bài của lớp; khoá học bị xoá.
- [ ] **Bước 2:** Viết test migration cho hai hàm thuần đặt trong file migration: `match_copies(bank_rows, copy_rows) -> dict[int, int]` (dùng bản sao riêng của logic `problem_content_identity`; khớp 0 hoặc nhiều bài thì bỏ qua) và `backfill_solves(connection)` (mỗi cặp sinh viên và bài nguồn một dòng, `first_solved_at` = giờ nộp sớm nhất của bài `accepted`, `counts_for_streak = false`).
- [ ] **Bước 3:** Viết test quyền: mỗi endpoint × chưa đăng nhập / Admin / Teacher / Student, đúng 401 hoặc 403 với vai trò không được phép.
  Test PostgreSQL `tests/integration/postgres/test_practice_migration_postgres.py`: `upgrade`, `downgrade`, `upgrade` lại trên DB có dữ liệu.
- [ ] **Bước 4:** Chạy, xác nhận fail. Viết model, migration (`down_revision = 'c6d7e8f9a0b1'`, có `downgrade`), schema, router, khung service, config, builder.
- [ ] **Bước 5:** `ci.yaml`: job PostgreSQL chạy cả thư mục `tests/integration/postgres`, đường dẫn báo cáo giữ nguyên.
- [ ] **Bước 6:** Chạy `pytest tests/unit/modules/practice tests/unit/migrations tests/integration/api/test_practice_access.py tests/integration/api/test_course_delete.py`, `ruff check .`, `alembic heads` ra đúng một head. Commit `feat(practice): add roadmap schema and API contract`.

## Task 2 (A): Tiến độ và luật qua chặng

**File:** `modules/practice/progress.py`, `tests/unit/modules/practice/test_progress.py`, `tests/integration/postgres/test_practice_progress_postgres.py`.

**Quy tắc cài đặt:**

- Khoá canonical của bài: `source_problem_id` nếu có, không thì `problem_id`.
- `sync_progress`: thêm `problem_solve` thiếu từ bài nộp `accepted` (trên lớp lẫn luyện tập), lùi `first_solved_at` nếu có mốc sớm hơn, rồi `recompute_stages`. Chỉ ghi khi có thay đổi.
- `recompute_stages`: duyệt các chặng `published` theo `position`. Chặng đầu luôn mở; chặng sau mở khi chặng liền trước trong danh sách này đã qua, hoặc đã có dòng `student_stage`. Chặng mở thì xét qua chặng. Không bao giờ xoá dòng hay bỏ `passed_at`. Đạt cả hai điều kiện thì ghi `completed`.
- `record_accepted`: mở session riêng, trên PostgreSQL đặt `SET LOCAL lock_timeout = '2s'`, bỏ qua nếu bài không còn `accepted`. Mọi exception được log rồi nuốt.
- Phần lõi `_sync(session, ...)` và `_recompute(session, ...)` **không commit**. `sync_progress`, `recompute_stages`, `record_accepted` commit đúng một lần ở cuối, vì `SET LOCAL` hết tác dụng sau mỗi commit.
- Thêm dòng bằng `INSERT ... ON CONFLICT` với `insert` của từng dialect, chạy được cả SQLite và PostgreSQL.
- Ngưỡng 80% tính bằng số nguyên: `(4 * n + 4) // 5`.
- `unlocked_stage_ids` chỉ trả chặng đang `published`.
- `progress.py` chỉ import từ `app.models` và `app.core`.

- [ ] **Bước 1:** Viết test:

```python
@pytest.mark.parametrize("practice,apply,via", [
    (3, 1, None), (3, 2, "completed"), (2, 3, "completed"), (0, 3, "skipped"), (0, 2, None), (1, 2, None),
])
def test_pass_rule_with_three_plus_three(practice, apply, via): ...
def test_twelve_practice_and_no_apply_does_not_pass(): ...
def test_first_published_stage_is_unlocked_without_any_solve(): ...
def test_stage_solved_before_unlock_passes_and_cascades(): ...      # giải sẵn chặng 2, qua chặng 1 -> chặng 3 mở
def test_newly_published_stage_unlocks_for_finished_student(): ...
def test_inserted_stage_does_not_relock_later_stage(): ...
def test_unpublished_stage_is_skipped_when_finding_previous(): ...
def test_removing_required_item_lets_student_pass(): ...
def test_solving_class_copy_counts_for_bank_problem(): ...
def test_earlier_accept_moves_first_solved_at_back(): ...
def test_sync_restores_missing_solve(): ...
def test_sync_twice_writes_nothing_new(): ...
def test_record_accepted_swallows_errors(): ...
def test_record_accepted_ignores_non_accepted(): ...
```

- [ ] **Bước 2:** Chạy, xác nhận fail. Cài đặt. Chạy lại, xác nhận pass.
- [ ] **Bước 3:** Test PostgreSQL (bỏ qua khi thiếu `RUN_POSTGRES_TESTS=1`): hai thread cùng `record_accepted` cho hai bài khác nhau, là bài thứ 4 và 5 của một chặng; sau `sync_progress` chặng đã qua và không trùng dòng. Thêm test dòng `student_stage` bị transaction khác khoá: `record_accepted` trả về trong khoảng 2 giây và không raise.
- [ ] **Bước 4:** `ruff check .`, commit `feat(practice): track solved problems and stage progress`.

## Task 3 (A): API lộ trình của sinh viên

**File:** `modules/practice/roadmap_service.py`, `tests/integration/api/test_practice_roadmap.py`.

**Dùng:** `sync_progress`, `solved_problem_ids` từ T2.

`get_roadmap` và `get_stage` gọi `sync_progress` trước. `current_stage_id` là chặng `unlocked` có `position` lớn nhất, `null` khi đã qua hết hoặc chưa có chặng. Chặng khoá: `StageLockedError(ForbiddenError)`, mã `STAGE_LOCKED`. Chặng nháp hoặc không tồn tại: 404. Số truy vấn của `get_roadmap` không tăng theo số chặng.

- [ ] **Bước 1:** Viết test: chưa có chặng nào trả danh sách rỗng; ẩn chặng nháp; ba trạng thái và các số đếm; `current_stage_id`; 403 khi khoá; 404 khi nháp; thứ tự bài theo `section` rồi `position`; số truy vấn với 2 và 6 chặng bằng nhau (dùng cách đếm truy vấn đã có trong repo).
- [ ] **Bước 2:** Cài đặt, chạy pass, `ruff check .`, commit `feat(practice): add student roadmap API`.

## Task 4 (B): Máy chấm và hàng đợi riêng

**File:** `modules/submissions/judge0/service.py`, `grading_queue.py`, `tests/unit/modules/submissions/test_practice_grading.py`.

**Tạo ra cho T5:**

```python
# judge0/service.py
def run_problem(session, problem: Problem, data: CodeRequest, user_id: UUID, *, practice: bool = False) -> RunResponse
def create_submission(session, problem: Problem, data: CodeRequest, user_id: UUID) -> Submission
    # kiểm tra testcase và ngôn ngữ, thêm dòng, flush; KHÔNG commit, không enqueue, không kiểm tra "đang chấm"
def requeue_submission(session, submission: Submission) -> None      # đặt lại về pending, queued_at = now; không commit, không enqueue
def grade_submission(submission_id: int, practice: bool = False) -> None
# grading_queue.py
def enqueue(submission_id: int, delay_seconds: float = 0, *, practice: bool = False) -> None
```

- `run` và `submit` trên lớp giữ nguyên chữ ký và hành vi, chỉ gọi lại hai hàm chung.
- Luồng trên lớp vẫn gọi `enqueue(id)` và `grade_submission(id)` không kèm `practice`, vì nhiều test cũ mock theo chữ ký này. Giữ `_executor`, `_get_executor()`, `_run_slot(user_id)` dùng được như cũ; phần luyện tập có executor và semaphore riêng.
- `create_submission` đặt `queued_at` và `submitted_datetime` bằng cùng một giá trị.
- `queued_at` đặt khi nộp và khi chấm lại. `PENDING_TTL` và phép kiểm tra "đang chấm" tính theo `coalesce(queued_at, submitted_datetime)`. `submitted_datetime` không đổi khi chấm lại.
- `grade_submission` lưu `total_testcases = len(testcases)`. Sau khi `claim.finish` trả `True` và status là `accepted` thì gọi `progress.record_accepted(submission_id, engine)` với `engine` của module này, cho cả bài trên lớp. Bọc `try/except` có log: đây là worker nền, không phải router.
- Mọi lần hẹn chấm lại giữ đúng hàng đợi. `start()` đưa bài dở dang có `Problem.lesson_id` rỗng vào hàng đợi luyện tập. `stop()` dừng cả hai.
- Hạn mức chạy thử luyện tập dùng semaphore riêng. Vẫn chỉ một lượt chạy thử mỗi sinh viên.
- `get_result` trả `total_testcases` đã lưu, rỗng thì đếm như cũ.

- [ ] **Bước 1:** Viết test: bài luyện tập không chiếm worker trên lớp (executor lớp bị chặn thì bài luyện tập vẫn chấm, và ngược lại); khởi động lại phân đúng hàng đợi; hẹn lại giữ đúng hàng đợi; hết lượt chạy thử luyện tập không làm lớp học nhận `JUDGE_BUSY`; `record_accepted` được gọi sau commit, không gọi khi sai hoặc mất lease; `record_accepted` ném lỗi thì kết quả vẫn lưu; bài nộp từ hôm trước chấm lại gặp Judge0 lỗi thì về `pending`, không về `internal_error` ngay; `get_result` giữ tổng cũ sau khi thêm testcase.
- [ ] **Bước 2:** Cài đặt. Chạy test mới cùng `tests/unit/modules/submissions`, `tests/unit/modules/judge0`, `tests/integration/api/test_submissions.py`. Test cũ chỉ được sửa phần mock Timer, executor hoặc `enqueue` khi thật cần, không đổi điều nó kiểm tra; ghi rõ từng chỗ trong báo cáo.
- [ ] **Bước 3:** `ruff check .`, commit `feat(grading): add separate practice queue and progress hook`.

## Task 5 (B): Nộp bài luyện tập

**File:** `modules/practice/submission_service.py`, `tests/integration/api/test_practice_submissions.py`.

**Dùng:** hàm của T4; `unlocked_stage_ids`, `solved_problem_ids`, `sync_progress` của T2. Khi T2 chưa gộp thì viết code trước, chạy test sau khi gộp.

- Quyền vào bài: bài ngân hàng, và (thuộc chặng `published` đang mở, hoặc đã từng nộp bài đó). Không đạt thì gọi `sync_progress` một lần rồi xét lại, vẫn không đạt thì 404. Nộp và chạy thử còn cần `practice_enabled`, tắt thì 409; xem đề và lịch sử vẫn được.
- `submit` và `regrade` khoá dòng `user` (`with_for_update`) tới khi commit. `submit` trả 409 nếu sinh viên có bài luyện tập **mới nộp** đang chấm (`queued_at = submitted_datetime`), để đợt chấm lại của Admin không chặn họ nộp bài. `regrade` trả 409 nếu có bất kỳ bài luyện tập nào đang chấm.
- `regrade`: chỉ chủ bài, chỉ bài luyện tập, chỉ `internal_error`.
- `rejudge_failed`: bài ngân hàng, 404 nếu là bài trong buổi học. Đưa về hàng đợi mọi bài có kết quả cuối khác `accepted` (gồm `internal_error`) của những sinh viên **chưa giải** bài đó. Commit cả loạt rồi mới enqueue; backend dừng giữa chừng thì `start()` tự nhặt lại.
- `testcases_changed` đúng khi `testcases_updated_at` sau `coalesce(queued_at, submitted_datetime)`; khi đó `testcase_results` rỗng và testcase mẫu không kèm trạng thái.
- Phân trang: `page` ≥ 1, `page_size` 1–100, mặc định 20.

- [ ] **Bước 1:** Viết test:
  - mở thẳng bài ở chặng 1 khi chưa có dòng `student_stage` nào: 200;
  - bài chặng khoá, chặng nháp, bài ngoài chặng, bài của lớp: 404 ở cả xem, chạy thử, nộp;
  - bài đã nộp vẫn mở được sau khi chặng bị gỡ;
  - không lộ testcase ẩn; `complexity` rỗng trước khi giải, có sau khi giải;
  - bài đang chấm chặn bài khác; quá hạn chờ thì không chặn;
  - bài nộp của người khác 404 ở xem và chấm lại; chấm lại bài `wrong_answer` 409;
  - `rejudge_failed` đếm đúng, giữ giờ nộp, bỏ qua bài `accepted` và bài đang chấm;
  - đợt chấm lại đang chạy không chặn sinh viên nộp bài mới; gián đoạn sau commit thì `start()` chấm tiếp;
  - `page=0` và `page_size=101` trả 422;
  - bài luyện tập không xuất hiện ở `/submissions/mine`, `/submissions/pending`, bảng điểm và dashboard.
  - PostgreSQL (`tests/integration/postgres/test_practice_submit_postgres.py`): hai request nộp đồng thời, đúng một request thành công.
- [ ] **Bước 2:** Cài đặt, chạy pass, `ruff check .`, commit `feat(practice): add practice submission API`.

## Task 6 (C1): API quản lý lộ trình

**File:** `modules/practice/admin_service.py`, `tests/integration/api/test_admin_roadmap.py`.

- `position` liên tục từ 1; tạo mới xếp cuối; xoá thì dồn lại. `reorder` phải đủ và đúng mọi chặng, thiếu, thừa hoặc trùng thì 422.
- `delete_stage`: 409 nếu đang công bố hoặc đã có `student_stage`.
- `replace_items`: bài không phải bài ngân hàng thì 404; bài đang ở chặng khác thì 409, nêu tên chặng; chặng đang công bố mà danh sách mới có `publish_issues` thì 409 và không đổi gì. `update_stage` trên chặng công bố áp dụng cùng luật với bài đọc.
- `publish_issues` theo mã `PublishIssue`, ví dụ `MISSING_APPLY` với `current=2`, `required=3`.
- `replace_items`: xoá, `flush()`, rồi mới thêm, nếu không sẽ đụng unique `problem_id`. Có test gửi lại danh sách trùng một phần.
- `get_health`: `eligible_problems` là số bài ngân hàng bật luyện tập và có testcase. `low_problem_students` là số sinh viên có `student_stage` mà số bài đó họ chưa giải dưới 7.

- [ ] **Bước 1:** Viết test cho từng luật trên, gồm nhánh lỗi, danh sách rỗng, và 404 khi chặng không tồn tại.
- [ ] **Bước 2:** Cài đặt, chạy pass, `ruff check .`, commit `feat(practice): add admin roadmap management API`.

## Task 7 (C2): Ngân hàng đề và AI review

**File:** `modules/problems/{schemas,service}.py`, `modules/testcases/service.py`, `modules/ai_review/service.py`, `backend/tools/clear_problems.py`, test trong `tests/unit/modules/problems/test_practice_bank_rules.py`, bổ sung `tests/unit/tools/test_clear_problems.py` và test AI review.

- `copy_problems_to_lesson`: `source_problem_id` = nguồn của bài gốc; nếu gốc là bài ngân hàng thì là id của nó; còn lại để rỗng.
- Bài trong buổi học đổi chữ ký hoặc testcase (qua PATCH, upload file, hoặc API từng testcase) thì xoá `source_problem_id`. Đổi riêng `is_sample` hoặc gửi lại đúng bộ testcase cũ thì **không** tính là đổi ở đây. Đường API từng testcase nằm ở `modules/testcases/service.py`.
- Bài ngân hàng: cho sửa testcase và giới hạn thời gian khi đã có bài nộp; 409 khi còn bài `pending`/`processing`. Đổi chữ ký vẫn 409. Mọi lần đổi testcase, gồm cả đổi `is_sample`, đặt `testcases_updated_at`. Bài trong buổi học giữ luật cũ.
- Điền `practice_enabled` và `in_roadmap` (thuộc chặng đang công bố) theo field T1 đã khai báo. Tắt khi bài đang ở chặng công bố thì 409. PATCH bài trong buổi học bỏ qua field này.
- `delete_bank_problem`: 409 khi bài nằm trong một chặng, kể cả chặng nháp.
- `is_fully_accepted` so với `submission.total_testcases`, rỗng thì dùng tổng của bài.
- `clear_problems`: xoá thêm `roadmap_item`, `problem_solve`, và in số lượng.

- [ ] **Bước 1:** Viết test cho từng luật, kèm test chứng minh bài trong buổi học vẫn 409 như cũ ở cả ba đường sửa testcase, và `test_accepted_submission_can_be_reviewed_after_testcase_added`, và `practice_enabled: null` giữ nguyên giá trị.
  Test cũ duy nhất được đổi kỳ vọng: `test_case_changes_reject_existing_submission` trong `test_problem_service.py`, từ "có bài nộp là 409" thành "còn bài đang chấm là 409, đã chấm xong thì sửa được". Không đổi tên hay ý nghĩa `_has_submissions` và `_assert_no_submissions`.
- [ ] **Bước 2:** Cài đặt. Chạy test mới cùng `tests/unit/modules/problems`, `tests/unit/modules/ai_review`, `tests/integration/api/test_problem_bank_permissions.py`, `test_testcases.py`, `test_lessons.py`, `test_ai_review.py`, `tests/unit/tools`.
- [ ] **Bước 3:** `ruff check .`, commit `feat(problems): allow safe bank edits for practice problems`.

## Task 8 (D): Lớp dữ liệu và phần làm bài dùng chung

**File:** tạo `lib/types/practice.ts`, `lib/api/endpoints/practice.ts`, `lib/api/endpoints/admin-roadmap.ts`, `lib/hooks/use-practice.ts`, `lib/hooks/use-admin-roadmap.ts`, `lib/i18n/messages/practice.ts`, `components/student/problem-workspace.tsx`, `components/shared/markdown.tsx`, `lib/i18n/messages/admin-roadmap.ts` kèm test; sửa trang làm bài trên lớp và các file dùng chung đã liệt kê ở bảng chủ file, gồm mục menu và breadcrumb cho cả sinh viên lẫn Admin. Thêm `practice_enabled`, `in_roadmap` vào type bài ngân hàng của Admin và danh sách bài của giảng viên.

- Type khớp schema T1, gồm mọi field có thể `null`.
- `ProblemWorkspace` nhận đề, `onRun`, `onSubmit` và phần header; tự giữ code, ngôn ngữ và việc chờ kết quả. Trang trên lớp dùng lại nó, giao diện và hành vi không đổi. Thêm prop `collapseHint` (mặc định `false`).
- `Markdown` dùng `react-markdown`, không bật HTML thô, link ngoài mở tab mới.
- Hook nộp bài luyện tập làm mới dữ liệu lộ trình và chặng khi có kết quả cuối.

- [ ] **Bước 1:** Test: trang làm bài trên lớp hiện có vẫn pass không sửa kỳ vọng; `collapseHint` che gợi ý tới khi bấm; HTML thô trong markdown không được dựng; mapping API khi field là `null`.
- [ ] **Bước 2:** Cài đặt, `npm run lint`, `npx tsc --noEmit`, `npm test`. Commit `feat(practice-ui): add practice data layer and shared workspace`.

## Task 9 (D): Giao diện sinh viên

**File:** `app/(dashboard)/student/practice/page.tsx`, `practice/stages/[id]/page.tsx`, `practice/problems/[id]/page.tsx`, `practice/history/page.tsx`, `components/student/practice/*`, kèm test.

- Bản đồ chặng: ba trạng thái phân biệt bằng icon và chữ, không chỉ bằng màu; chặng khoá không bấm được và ghi điều kiện mở; chặng hiện tại nổi bật; dùng được trên màn hình 375px.
- Trang chặng: bài đọc theo ngôn ngữ đang chọn, ba nhóm bài, tiến độ, nhắc rằng đúng 3 bài Vận dụng thì được vượt chặng.
- Trang làm bài: dùng `ProblemWorkspace`; khi vừa qua chặng thì báo và có nút sang chặng kế; bài `internal_error` có nút chấm lại.
- Lịch sử có phân trang và xem chi tiết; hiện thông báo khi `testcases_changed`.
- Đủ trạng thái đang tải, lỗi, rỗng (chưa công bố chặng nào). Tôn trọng `prefers-reduced-motion`.

- [ ] **Bước 1:** Test từng trạng thái chặng, trạng thái rỗng, 403 chặng khoá, qua chặng, chấm lại, tiếng Anh.
- [ ] **Bước 2:** Cài đặt, chạy đủ lệnh kiểm tra và `npm run build`. Commit `feat(practice-ui): add student roadmap pages`.

## Task 10 (D): Giao diện Admin và giảng viên

**File:** `app/(dashboard)/admin/roadmap/page.tsx`, `admin/roadmap/[id]/page.tsx`, `components/admin/roadmap/*`, sửa trang chi tiết bài ngân hàng của Admin và `problem-bank-picker.tsx`, kèm test.

- Danh sách chặng: tạo, sửa, xoá, đổi thứ tự bằng nút lên/xuống, công bố/gỡ; hiện `publish_issues` và số liệu `health`.
- Trang sửa chặng: thông tin hai ngôn ngữ, bài đọc có xem trước, chọn bài từ ngân hàng (tìm, lọc level và tag), đổi nhóm và thứ tự.
- Chi tiết bài ngân hàng: bật/tắt luyện tập, nút "Chấm lại bài chưa đạt" có hộp xác nhận.
- Trang chọn bài của giảng viên: nhãn "Đang mở cho luyện tập" khi `in_roadmap`.

- [ ] **Bước 1:** Test: nút công bố bị khoá khi có `publish_issues`; lỗi 409 hiện thông báo của backend và không mất dữ liệu đang sửa; đổi thứ tự gửi đủ danh sách; nhãn cho giảng viên.
- [ ] **Bước 2:** Cài đặt, chạy đủ lệnh kiểm tra và `npm run build`. Commit `feat(practice-ui): add admin roadmap management`.

## Nội dung (N), chạy từ đợt 1

- **N1. Bài đọc:** `content/roadmap/<NN-slug>/reading.vi.md` và `reading.en.md` cho 11 chặng. Mỗi bài 400–700 từ: khi nào dùng, ví dụ chạy tay, code mẫu Python, độ phức tạp, lỗi thường gặp. Chặng 2 dạy cách tính độ phức tạp.
- **N2. Kiểm kê và soạn bài:** cần Docker để đếm bài có sẵn. Khi chưa có thì soạn trước chặng 1–3 (21 bài) vào `problems.json` theo format import, kèm `solutions.json` (lời giải Python). Mỗi bài ≥ 10 testcase, 3 testcase mẫu, một đáp án duy nhất, nội dung tự viết, không chép đề từ trang khác. Expected output phải do chạy lời giải sinh ra. Reviewer tự viết lời giải thứ hai để đối chiếu.
- Chạy qua Judge0 khi Docker bật. Người dùng duyệt nội dung trước khi import.

## Task 11: Ghép và tài liệu

- [ ] **Bước 1:** Viết `docs/api-design-practice.md`, `docs/use-cases-practice.md`; cập nhật `api-design-problem.md`, `api-design-submission.md`, `api-design-ai-review.md`, `testing-strategy.md`, `diagrams/erd.puml`, README và `deploy-ec2-cd.md` (hai biến môi trường mới, và quy tắc `GRADING_WORKERS + PRACTICE_GRADING_WORKERS` không vượt `COUNT` của Judge0).
- [ ] **Bước 2:** Viết `tests/integration/api/test_practice_flow.py`: Admin tạo và công bố 2 chặng → sinh viên giải 5/6 bài (Judge0 giả lập) → chặng 2 mở → bảng điểm của lớp không đổi.
- [ ] **Bước 3:** Chạy toàn bộ test backend và frontend. Khi có Docker: `alembic upgrade head` trên DB có dữ liệu, test PostgreSQL, và đi hết luồng trên trình duyệt với Judge0 thật. Thêm kịch bản JMeter nộp bài luyện tập và bài trên lớp cùng lúc, so thời gian chờ của bài trên lớp với khi không có luyện tập.
- [ ] **Bước 4:** Agent mới review cả nhánh, sửa hết lỗi, rồi hỏi người dùng trước khi push và mở PR.

## Cần người dùng

| Khi nào | Việc |
|---|---|
| Trước Bước 3 của T11 | Bật Docker Desktop |
| Trước khi import | Duyệt bài đọc và bài tập |
| Cuối đợt 3 | Đồng ý push, mở PR; merge PR backend trước PR frontend |

## Đã review

Một agent độc lập đối chiếu kế hoạch với code và nêu 18 mục, đều đã xử lý ở trên. Quan trọng nhất: ghi tiến độ dùng đúng DB của test (tránh ghi nhầm DB thật), chốt ai commit và ai đưa bài vào hàng đợi, cách chuẩn bị worktree, và tách file dùng chung của T9 và T10.
