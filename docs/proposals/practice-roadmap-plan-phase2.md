# Kế hoạch triển khai giai đoạn 2: lửa cá nhân và bài hôm nay

> Các task chạy song song theo mục "Cách chạy". Theo dõi tiến độ bằng checkbox.

**Mục tiêu:** mỗi ngày sinh viên có sẵn một bài vừa sức, và làm đúng bài mới thì giữ được lửa.

**Kiến trúc:** ngày có lửa được ghi vào `streak_day` cùng lúc với tiến độ (`progress._sync`) và luôn bù lại được từ bài nộp. Chuỗi, kỷ lục và lượt đóng băng **không lưu**, mà tính lại từ danh sách ngày bằng một hàm thuần. Bài hôm nay được chọn và ghi ở lần gọi `GET /practice/today` đầu tiên trong ngày.

**Công nghệ:** như giai đoạn 1, không thêm thư viện.

**Thiết kế:** [practice-roadmap.md](practice-roadmap.md), mục 3.5, 4, 5, 6, 7, 9, 10, 13. Agent phải đọc cả hai file.

## Ràng buộc chung

- Ngày tính theo giờ Việt Nam (`VN_TZ`), theo **giờ nộp**, tính ở Python. Mỗi request lấy `now` đúng một lần rồi truyền xuống.
- 2 lượt đóng băng mỗi tháng dương lịch, không cộng dồn, trừ vào tháng của ngày bị lỡ. Chuỗi đang bằng 0 thì không tốn lượt.
- Dòng `streak_day` không bao giờ bị xoá.
- Bài hôm nay luôn là bài ngân hàng, bật `practice_enabled` và có dòng testcase thật.
- Ghi nhận lửa lỗi thì kết quả chấm vẫn lưu, và được bù ở lần mở sau.
- Bài nộp trên lớp, bảng điểm, lịch sử lớp không đổi.
- Lỗi nghiệp vụ kế thừa `AppError`; router không `try/except`; phân quyền bằng `require_role(Role.STUDENT)`.
- Chữ trên giao diện có tiếng Việt và tiếng Anh. Hiệu ứng tôn trọng cài đặt giảm chuyển động.
- Comment và JSDoc tiếng Việt. Commit message tiếng Anh, conventional commit, không có dòng attribution.
- Route mới phải có test. Trước khi báo xong: `ruff check .` và pytest, hoặc `npm run lint`, `npx tsc --noEmit`, `npm test`.

## Chỗ thiết kế để ngỏ, đã chốt ở đây

| Câu hỏi | Quyết định |
|---|---|
| Hôm qua có bài đang chờ kết quả | Ngày đó **trung tính**: không tăng chuỗi, không trừ lượt, không làm mất lửa. Backend tính sẵn, giao diện không cần luật riêng |
| Bài nào được coi là "đang chờ" | Nộp hôm nay hoặc hôm qua, trạng thái `pending`, `processing` hoặc `internal_error`, và nếu đúng thì sẽ cho lửa (ba trường hợp ở Task 2). **Không xét `PENDING_TTL`**: bài quá hạn chờ vẫn được chấm, và giới hạn hai ngày đã đủ để không treo mãi. `internal_error` là lỗi máy chấm nên không phạt sinh viên |
| Bài vừa chấm xong đúng lúc đang mở trang | Đọc danh sách đang chờ **trước** khi bù tiến độ. Nếu đọc sau thì bài có thể lọt khe, lửa tắt trong chốc lát |
| Bài ôn giao ngày D, nộp ngày D+1 | Cho lửa ngày D+1 (theo giờ nộp). Ngày D+1 có bài riêng thì vẫn chỉ là một ngày có lửa |
| Nộp bài ôn bằng bản sao trên lớp | Không tính; chỉ bài nộp ở khu luyện tập |
| Bài hôm nay được giải qua bản sao trên lớp | Tính là đã xong |
| Khi nào bài hôm nay là đã xong | Khi giờ giải thuộc **hôm nay**. Bài nộp 23:59 hôm qua, hôm nay mới chấm xong thì lửa thuộc hôm qua, nên phải đổi sang bài khác để sinh viên còn bài giữ lửa hôm nay |
| Bài đang chờ kết quả từ hôm trước | Không chọn làm bài hôm nay |
| Bài bị tắt hoặc mất testcase giữa ngày | Đổi bài khác, trừ khi đã làm xong hoặc có bài nộp hôm nay đang chấm. Bài đã tắt thì không mở được qua quyền "bài hôm nay" nữa |
| Bài bị gỡ khỏi chặng giữa ngày | Giữ nguyên |
| Bài nằm ở chặng nháp hoặc chặng còn khoá | Không lấy ở nguồn 3. Ở nguồn 4 thì được, vì sinh viên đã giải rồi |
| Nhiều bài cùng level ở nguồn 3 | Lấy `problem_id` nhỏ nhất, để hai request cùng ra một bài |
| Chưa giải bài nào và không còn bài để giao | `problem` là `null`, giao diện báo chưa có bài; lửa vẫn hiện |
| Kết quả về trễ cho một ngày đã bị tính là lỡ | Tính lại nên lượt đóng băng của ngày đó được trả. Khác với "không hoàn lượt" của chuỗi đã mất |

**Ngày lửa được cộng muộn không được làm chuỗi ngắn đi.** Ví dụ có lửa ngày 20, 21, 23/01 và hôm nay 25/01 thì chuỗi là 3. Chấm lại một bài cũ thêm ngày 01/01, tính thẳng thì ngày 02 và 03 ăn hết hai lượt của tháng và chuỗi về 0. Vì vậy `streak_day` có cột `late`, và chuỗi được tính nhiều lần: lần lượt bỏ k ngày `late` cũ nhất, k từ 0 tới hết. Lấy kết quả có chuỗi dài nhất; bằng nhau thì còn nhiều lượt đóng băng hơn; vẫn bằng nhau thì giữ nhiều ngày hơn. Kỷ lục là số lớn nhất của mọi cách tính. Lịch và `lit_today` vẫn hiện mọi ngày có lửa.

Không bỏ tất cả ngày `late` cùng lúc, vì một ngày muộn có thể đang nối chuỗi: có lửa ngày 20, 21, 23/01 và ngày 22 `late`, hôm nay 26/01 thì chuỗi là 4, và thêm ngày 01/01 `late` vẫn phải là 4.

## Cách chạy

```
Đợt 1   T1 nền DB + khung API ─────┐     T5 nền giao diện (làm theo schema trong kế hoạch)
                                   ▼
Đợt 2   A: T2 lửa   B: T3 bài hôm nay   C: T4 ngân hàng đề   D: T6 khung lửa + T7 thắp lửa
                                   ▼
Đợt 3   T8 ghép, PostgreSQL, docs → review cả nhánh → hỏi người dùng trước khi mở PR
```

- Nhánh backend `feature/practice-streak` tách từ `feature/practice-roadmap`. Nhánh giao diện `feature/practice-streak-ui` tách từ `feature/practice-roadmap-ui`, gộp nhánh backend vào khi T2–T4 xong.
- T6 và T7 chờ T5. T2, T3, T4 chờ T1. Còn lại không chờ nhau: T1 để hàm của `streak.py` trả giá trị rỗng hợp lệ nên T3 chạy được API; test của T3 cần trạng thái lửa thì thay thế hàm đó, T8 kiểm lại bằng hàm thật.
- Mỗi task một worktree. Xong thì một agent **khác** review ngay, không chờ task khác. Tối đa 3 vòng sửa.
- Mọi lệnh pytest đặt sẵn `DB_SERVER=127.0.0.1 DB_PORT=1 DB_USER=x DB_PASSWORD=x DB_NAME=x`.
- Không push, không mở PR, không merge vào `develop` khi người dùng chưa đồng ý.

### File thuộc về ai

| Chủ | File |
|---|---|
| T1 | `models/entities.py`, `models/__init__.py`, migration, `api/practice.py`, `modules/practice/schemas.py`, khung `streak.py`, `daily_service.py`, `eligibility.py`, `builders.py`, `admin_service.get_health`, `test_admin_roadmap.py` |
| | *Test đi theo chủ của file được test. Test đang có bị ảnh hưởng thì chủ task sửa.* |
| T2 | `modules/practice/streak.py`, `modules/practice/progress.py` |
| T3 | `modules/practice/daily_service.py`, `modules/practice/submission_service.py` |
| T4 | `modules/problems/service.py`, `backend/tools/clear_problems.py` |
| T5 | `lib/types/practice.ts`, `lib/api/endpoints/practice.ts`, `lib/hooks/use-practice.ts`, `messages/practice.ts`, `test/fixtures/practice.ts`, MSW handlers |
| T6 | `components/student/practice/today-panel.tsx`, `streak-calendar.tsx`, trang Lộ trình, `student-dashboard-page.tsx`, cùng `roadmap-page.test.tsx` và hai test của trang Tổng quan |
| T7 | `use-streak-lit.ts`, `streak-lit-banner.tsx`, `result-actions.tsx`, trang làm bài, `submission-detail.tsx`, `globals.css` (chỉ thêm keyframes nếu cần), cùng `problem-page.test.tsx`, `history-page.test.tsx`, `result-actions.test.tsx` |
| T8 | `docs/**`, `backend/tests/integration/postgres/**`, `backend/tests/integration/api/test_practice_today_flow.py` |

T6 và T7 cần thêm chữ thì báo người điều phối, không tự sửa `messages/practice.ts`.

## Dễ sai nhất

1. Nộp 23:59, chấm xong 00:05: lửa thuộc ngày hôm trước (T2).
2. Mở trang lúc bài hôm qua còn đang chấm: không thấy mất lửa hay trừ lượt (T2, T3).
3. Nộp 23:59, mở trang 00:01 rồi bài mới chấm xong: bài hôm nay không được tự thành "xong" (T3).
4. Hai tab cùng mở lần đầu trong ngày: cùng một bài (T3, T8).
5. Admin xoá bài ngân hàng có bản sao trên lớp: bài giải từ trước khi có tính năng không được cho lửa (T4).
6. Để tab mở qua nửa đêm rồi quay lại: trang hiện đúng ngày mới (T5).

---

## Task 1: Nền dữ liệu và khung API

Model:

```python
class StreakDay:      # streak_day, PK (student_id, day), FK user
    day: date; kind: str            # solved | review
    late: bool = False              # ghi khi ngày đó đã trước hôm qua
class DailyProblem:   # daily_problem, PK (student_id, day), FK user
    day: date; problem_id: int      # FK problem CASCADE, có index
    source: str                     # stage | extra | bank | review
```

Schema (`schemas.py`), là hợp đồng mà giao diện làm theo:

```python
DailySource = Literal["stage", "extra", "bank", "review"]
CalendarStatus = Literal["lit", "frozen", "pending", "none"]
class DailyProblemResponse: problem_id: int; title: str; level: str; source: DailySource; done: bool
class CalendarDay:          day: date; status: CalendarStatus
class StreakResponse:       current: int; longest: int; freezes_left: int; freezes_per_month: int
                            lit_today: bool; calendar: list[CalendarDay]   # đúng 30 ngày, cũ → mới, cuối là hôm nay
                            waiting: Literal["grading", "failed"] | None   # có cả hai thì "grading"
class TodayResponse:        date: date; problem: DailyProblemResponse | None; streak: StreakResponse
```

Khung, thân hàm trả giá trị rỗng hợp lệ (chuỗi 0, lịch 30 ngày `none`, `problem = null`, `is_daily_problem` là `False`):

```python
# eligibility.py: cài đặt luôn. Nơi DUY NHẤT định nghĩa "bài ngân hàng dùng được để luyện".
def eligible_problem_filters() -> tuple: ...  # lesson_id NULL, practice_enabled, EXISTS testcase
# streak.py (T2)
FREEZES_PER_MONTH = 2
def compute_streak(lit: Set[date], pending: Set[date], today: date) -> StreakState: ...
class WaitingDays:    # dataclass: days: frozenset[date]; reason: Literal["grading", "failed"] | None
def waiting_days(session, student_id: UUID, now: datetime) -> WaitingDays: ...
def get_streak(session, student_id: UUID, today: date, waiting: WaitingDays) -> StreakResponse: ...
# daily_service.py (T3)
def get_today(session, current_user: User) -> TodayResponse: ...
def is_daily_problem(session, problem_id: int, student_id: UUID, today: date) -> bool: ...
```

- [ ] Migration `e8f9a0b1c2d3`, `down_revision = 'd7e8f9a0b1c2'`: tạo hai bảng; nạp thêm bài đã `accepted` mà chưa có trong `problem_solve` (giai đoạn 1 có thể ghi sót), rồi đặt `counts_for_streak = false` cho **mọi** dòng. Downgrade xoá hai bảng, không đổi lại `counts_for_streak`.
- [ ] Route `GET /practice/today`.
- [ ] `get_health` dùng `eligible_problem_filters()`. Helper `_bank` trong `test_admin_roadmap.py` phải tạo testcase thật, vì hiện chỉ đặt `total_number_testcase`.
- [ ] Builder `make_streak_day`, `make_daily_problem`.
- [ ] Test: migration (đã có dòng, thiếu dòng, bản sao trên lớp); route 401 và 403 với Giảng viên, Admin; xoá bài thì `daily_problem` mất mà `streak_day` còn; xoá cưỡng bức khoá học vẫn chạy; từng điều kiện của `eligible_problem_filters`.
- [ ] Commit: `feat(practice): add streak and daily problem schema`

## Task 2: Lửa

`compute_streak` duyệt từ ngày có lửa đầu tiên tới hôm nay:

- ngày có lửa: chuỗi +1, cập nhật kỷ lục;
- hôm nay chưa có lửa, hoặc ngày đang chờ: bỏ qua;
- ngày lỡ khi chuỗi > 0: còn lượt trong tháng của ngày đó thì đóng băng, hết thì chuỗi về 0.

`StreakState`: `current`, `longest`, `freezes_left` (của tháng chứa hôm nay), `frozen: frozenset[date]`. Ngày vừa chờ vừa có lửa thì tính là có lửa.

- [ ] Test `compute_streak`, đủ các dòng sau:

| Ngày có lửa | Hôm nay | Chuỗi | Kỷ lục | Còn lượt | Đóng băng |
|---|---|---|---|---|---|
| không có | 04/01 | 0 | 0 | 2 | |
| 01, 02, 03/01 | 04/01 | 3 | 3 | 2 | |
| 01, 03/01 | 03/01 | 2 | 2 | 1 | 02 |
| 01/01 | 04/01 | 1 | 1 | 0 | 02, 03 |
| 01/01 | 05/01 | 0 | 1 | 0 | 02, 03 |
| 01, 05/01 | 07/01 | 0 | 1 | 0 | 02, 03 |
| 30/01 | 03/02 | 1 | 1 | 0 | 31/01, 01, 02/02 |
| 30/12, 01/01 | 01/01 | 2 | 2 | 2 | 31/12 |
| 01/01, đang chờ 02/01 | 03/01 | 1 | 1 | 2 | |
| 10, 11, 13/01 | 13/01 | 3 | 3 | 1 | 12 |
| 01, 10, 11, 13/01 | 13/01 | 1 | 2 | 0 | 02, 03 |

- [ ] `get_streak` thử mọi điểm cắt ngày `late` như mục "Ngày lửa được cộng muộn". Test: 20, 21, 23/01 cộng 01/01 `late`, hôm nay 25/01 ra chuỗi 3; 20, 21, 23/01 cộng 22/01 `late`, hôm nay 26/01 ra chuỗi 4, thêm 01/01 `late` vẫn là 4; 09, 10/01 cộng 01/01 `late` vẫn còn 2 lượt; ngày `late` nối liền hai đoạn thì chuỗi dài ra; thử ngẫu nhiên việc thêm một ngày `late`.
- [ ] Ghi ngày trong `_sync`, sau `_save_solves` và trước `_recompute`, theo cách hiện có: có gì thiếu thì khoá sinh viên, đọc lại, rồi upsert.
  - Ngày `solved`: ngày VN của `first_solved_at` ở các `problem_solve` có `counts_for_streak`.
  - Ngày `review`: ngày VN của giờ nộp các bài `accepted` có `problem_id` đúng bằng bài ôn của ngày D, khi ngày nộp là D hoặc D+1.
  - `late = true` khi ngày đó trước hôm qua tính tại lúc ghi.
  - Trùng khoá: chỉ đổi `kind` khi đang là `review` và dòng mới là `solved`; giữ nguyên `late`.
- [ ] `waiting_days`: theo bảng "Chỗ để ngỏ". Bài nộp sẽ cho lửa khi: bài chưa có trong `problem_solve`; hoặc đã có với `counts_for_streak = true` và giờ nộp sớm hơn `first_solved_at`; hoặc là bài ôn giao ngày D, nộp ở khu luyện tập ngày D hay D+1. Tránh import vòng: `judge0/service.py` đang import `progress`, nên `progress.py` không được import `streak.py`.
- [ ] `get_streak`: chỉ đọc; lịch ưu tiên `lit` → `pending` → `frozen` → `none`.
- [ ] Test ghi nhận: nộp 23:59:59 và 00:00:00 giờ VN; chấm trễ qua ngày; giải lại bài cũ; bản sao trên lớp của bài đã giải; bài chỉ có trên lớp; `counts_for_streak = false`; chấm lại làm mốc lùi ngày (giữ ngày cũ, thêm ngày mới); `review` lên `solved`; bài ôn nộp ở D−1, D, D+1, D+2; bài ôn nộp bằng bản sao; gọi lại lần hai không ghi gì; lỗi khi ghi lửa thì kết quả chấm vẫn còn và lần sau bù được; số truy vấn cố định.
- [ ] Test `waiting_days`: bài chưa giải, bài đã giải, bài ôn, quá `PENDING_TTL`, `internal_error`, nộp hôm kia, chấm lại bài cũ.
- [ ] Commit: `feat(practice): record streak days and compute streaks`

## Task 3: Bài hôm nay

`get_today` theo đúng thứ tự: lấy `now` → `waiting_days` → `sync_progress` → lấy hoặc chọn bài → `get_streak`.

- [ ] Chọn bài, chỉ lấy bài thoả `eligible_problem_filters()` chưa giải (trừ nguồn 4), và không có bài nộp đang chấm từ trước hôm nay:
  1. `stage`: bài bắt buộc của chặng đang mở xa nhất chưa qua; `practice` rồi `apply`, theo `position`, `item_id`.
  2. `extra`: các chặng đang công bố và đã mở, theo thứ tự chặng; mọi bài thử thách trước, rồi bài bắt buộc còn sót.
  3. `bank`: bài không có dòng `roadmap_item` nào. Level bắt đầu là level cao nhất đã giải ≥ 3 bài, chưa có thì `easy` (đếm cả bài chỉ có trên lớp); rồi lên khó hơn, rồi xuống dễ dần. Bỏ bài có bản sao `end_datetime >= now` trong khoá sinh viên đang ghi danh.
  4. `review`: bài ngân hàng đã giải; nhóm giải từ 30 ngày trước trở lên đi trước. Trong nhóm: lâu chưa được giao ôn nhất (chưa từng giao thì đứng đầu), rồi `first_solved_at` cũ nhất, rồi `problem_id`.
- [ ] Ghi: đã có dòng dùng được thì chỉ đọc. Ngược lại khoá dòng `user`, đọc lại, chọn, khoá bài đã chọn bằng `FOR KEY SHARE` và kiểm lại điều kiện (Admin có thể vừa xoá), rồi upsert. Bài vừa mất thì chọn lại, tối đa 3 lần, sau đó trả `problem = null` và không ghi dòng nào.
- [ ] Đổi bài giữa ngày theo bảng "Chỗ để ngỏ".
- [ ] `done`: bài `review` thì có bài nộp `accepted` ở khu luyện tập từ 00:00 hôm nay; nguồn khác thì `first_solved_at` thuộc hôm nay. Bài đã giải với mốc trước hôm nay thì chọn bài khác.
- [ ] `_can_open` trong `submission_service.py` nhận thêm bài hôm nay của ngày hôm nay hoặc hôm qua, với điều kiện bài còn bật `practice_enabled`.
- [ ] Test: từng nguồn và thứ tự bên trong; chặng nháp, chặng khoá; ngân hàng rỗng; sinh viên mới tinh; bản sao còn hạn, hết hạn, ở khoá không ghi danh; gọi lại trong ngày ra cùng bài kể cả sau khi làm xong; sang ngày thì bài mới; bài bị xoá, tắt, mất testcase, gỡ khỏi chặng, khi đã xong và khi đang chấm; nộp 23:59, mở trang 00:01, chấm xong 00:02; bài đã tắt không mở được; mở, chạy, nộp bài hôm nay và hôm qua; hôm kia thì 404; bài của người khác thì 404; không lộ testcase ẩn.
- [ ] Commit: `feat(practice): add daily problem`

## Task 4: Ngân hàng đề và công cụ dọn dữ liệu

- [ ] `delete_bank_problem` (`problems/service.py:347`) gọi `_unlink_copies` trước khi xoá. Hiện `problem_solve` bị CASCADE xoá, rồi `sync_progress` ghi lại theo bản sao với `counts_for_streak = true`, nên bài giải trước khi có tính năng sẽ cho lửa.
- [ ] `_unlink_copies`: chỉ bản sao có giờ nộp bằng `first_solved_at` của bài gốc giữ nguyên cờ, bản sao còn lại đặt `false`. Nếu không, sinh viên giải hai bản sao ở hai ngày sẽ được thêm một ngày lửa.
- [ ] `clear_problems.py`: thêm `daily_problem` vào đếm, xoá và phần in ra, chạy được khi bảng chưa tồn tại; docstring ghi rõ `streak_day` được giữ.
- [ ] Test: xoá bài ngân hàng có bản sao đã giải với cờ `false` và cờ `true`, sau `sync_progress` cờ không đổi; hai bản sao giải ở hai ngày, khi xoá bài và khi đổi chữ ký; công cụ dọn khi có và khi chưa có bảng mới.
- [ ] Commit: `fix(problems): keep streak flag when deleting a bank problem`

## Task 5: Nền giao diện

- [ ] Type `Today`, `DailyProblem`, `Streak`, `CalendarDay` khớp schema T1. `getToday()`.
- [ ] `useToday()`: key `["practice", "today"]` để được làm mới cùng `practiceKeys.all`; `staleTime: 0`; tải lại khi quay lại tab; tự tải lại mỗi 5 giây khi `waiting` là `grading`.
- [ ] Fixture cho các trạng thái: chưa thắp, đã thắp, đang chờ, chuỗi 0, bài đã xong, `problem: null`, từng `source`. Handler MSW mặc định, để test của trang Tổng quan đang có không vỡ.
- [ ] Toàn bộ chữ vi/en cho T6 và T7.
- [ ] Commit: `feat(practice): add today API client and hook`

## Task 6: Khung lửa và bài hôm nay

`TodayPanel` dùng chung cho đầu trang Lộ trình và trang Tổng quan. Giữ phong cách hiện có.

- [ ] **Lửa:** số ngày, kỷ lục, lượt đóng băng còn lại. Chưa thắp thì lửa xám kèm lời nhắc; `waiting = grading` thì ghi đang chấm; `failed` thì báo máy chấm lỗi, lửa được giữ tạm và dẫn tới lịch sử luyện tập để chấm lại. Cả hai không báo mất lửa.
- [ ] **Lịch 30 ngày:** bốn trạng thái phân biệt được khi không nhìn màu (hình hoặc ký hiệu khác nhau), có nhãn cho trình đọc màn hình.
- [ ] **Bài hôm nay:** tên, level, lý do được chọn theo `source`, nút làm bài tới `/student/practice/problems/{id}`. Xong rồi thì hiện trạng thái xong và nút tới lộ trình. `null` thì báo chưa có bài.
- [ ] Trang Lộ trình chưa có chặng nào vẫn hiện khung này. Trang Tổng quan: khung tải lỗi thì hiện lỗi gọn tại chỗ có nút thử lại, phần còn lại của trang vẫn dùng được.
- [ ] Test từng trạng thái ở trên, hai ngôn ngữ, và kiểm bố cục ở bề rộng 375px.
- [ ] Commit: `feat(practice): show streak and daily problem`

## Task 7: Khoảnh khắc thắp lửa

- [ ] `useStreakLit`: cùng cách với `useStagePass`. Mốc là `lit_today = false` từ dữ liệu tải mới sau khi mở trang; báo khi cùng ngày đó chuyển sang `true`. Không lấy được mốc thì không báo.
- [ ] `StreakLitBanner` ở trang làm bài và trang chi tiết bài nộp: số ngày mới, ngọn lửa bùng lên một lần, tắt hiệu ứng khi người dùng giảm chuyển động; có vùng `aria-live` luôn được dựng sẵn. Vừa qua chặng vừa thắp lửa thì thông báo qua chặng đứng trên, và chỉ nó cuộn trang.
- [ ] Test: thắp lần đầu; bài thứ hai trong ngày không báo; nộp sai không báo; cache cũ không báo nhầm; đồng thời qua chặng; giảm chuyển động.
- [ ] Commit: `feat(practice): celebrate lighting the streak`

## Task 8: Ghép và hoàn tất

- [ ] Test luồng API: làm bài hôm nay thì lửa tăng; hôm sau bỏ lỡ thì trừ một lượt; lỡ ba ngày thì về 0 và kỷ lục còn; giải bài trên lớp cũng thắp lửa và bảng điểm, file Excel, lịch sử, dashboard của lớp không đổi.
- [ ] Test PostgreSQL: hai request đồng thời lần đầu trong ngày ra một bài; hai worker ghi cùng một ngày; `review` và `solved` ghi đồng thời; Admin xoá bài đúng lúc đang chọn; migration lên, xuống, lên.
- [ ] Chạy toàn bộ test backend, PostgreSQL và giao diện; build giao diện.
- [ ] Đi thử trên trình duyệt với backend thật: thắp lửa, đóng băng, mất lửa (chèn sẵn ngày trong database thử), bài ôn, tab mở qua ngày.
- [ ] Docs: `api-design-practice.md`, `use-cases-practice.md`, `deploy-ec2-cd.md` (migration mới, lửa mọi người bắt đầu từ 0), `problem-data-reset-guide.md`, `diagrams/erd.puml`, `roadmap.md`, và trạng thái giai đoạn 2 cùng luật ngày cộng muộn trong `proposals/practice-roadmap.md`.
- [ ] Một agent mới review cả hai nhánh.

**Không làm ở giai đoạn này:** đo tải JMeter. Giai đoạn 2 không đổi hàng đợi chấm; lượt đo của giai đoạn 1 vẫn còn nợ và cần Judge0 chạy thật.

## Ghép với PR #89

Bài thi của PR #89 cũng có `lesson_id` rỗng, nên có thể lọt vào bài hôm nay ở nguồn 3. Mọi chỗ chọn bài của giai đoạn này đi qua `eligible_problem_filters()`, nên khi ghép chỉ cần loại bài thi ở hàm đó và `_get_bank_problem`, kèm test. Bài thi làm đúng có cho lửa hay không sẽ quyết định khi ghép. Hai migration cùng nối vào `c6d7e8f9a0b1` nên cần sửa `down_revision`.
