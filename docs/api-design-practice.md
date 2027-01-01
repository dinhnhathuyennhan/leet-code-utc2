# Thiết kế API — Khu luyện tập (Practice)

Sinh viên tự luyện bài của ngân hàng đề theo một **lộ trình** gồm nhiều **chặng**, không cần học lớp nào. Mỗi ngày sinh viên có một **bài hôm nay** và giữ **lửa** cá nhân. Use case: [use-cases-practice.md](use-cases-practice.md). Lý do thiết kế: [proposals/practice-roadmap.md](proposals/practice-roadmap.md); chỗ nào hai tài liệu khác nhau thì tài liệu này đúng với code.

Code: `backend/app/api/practice.py`, `backend/app/api/admin_roadmap.py`, `backend/app/modules/practice/`.

## Quy ước

- `/practice/*` chỉ nhận **Student**, `/admin/*` chỉ nhận **Admin** (`require_role`, whitelist). Teacher không gọi được nhóm nào.
- **Bài luyện tập** là bài ngân hàng (`problem.lesson_id` và `problem.exam_id` đều null; bài của bài kiểm tra không phải bài luyện tập). **Bài nộp luyện tập** là `submission` trỏ thẳng vào bài ngân hàng, dùng chung máy chấm với bài trên lớp. Mã bài của lớp gọi qua `/practice` trả 404.
- **Không ảnh hưởng điểm môn học**: bảng điểm, file Excel, dashboard, `/submissions/pending` và `/submissions/mine` lấy bài nộp qua buổi học, nên không có bài nộp luyện tập.
- Testcase ẩn không bao giờ được trả về cho sinh viên. Với testcase ẩn chỉ có trạng thái và thời gian.
- Lỗi đi qua Global Exception Handler: `{"error_code": "...", "message": "..."}`. Lỗi chung: 401 chưa đăng nhập, 403 `FORBIDDEN` sai vai trò, 422 `VALIDATION_ERROR` tham số sai kiểu, hoặc id (trên đường dẫn, query, body) nằm ngoài khoảng -2147483648 đến 2147483647, hoặc `page` lớn hơn 2147483647.
- Tiêu đề, mô tả ngắn và bài đọc của chặng có bản tiếng Việt (`_vi`) và tiếng Anh (`_en`). Đề bài thì không.

## Luật tiến độ

**Đã giải** một bài: có ít nhất một bài nộp `accepted` ở bài đó, hoặc ở một bản sao trên lớp hay trong bài kiểm tra còn liên kết với nó (`problem.source_problem_id`, xem [api-design-problem.md](api-design-problem.md)). Điểm giảng viên sửa tay không tính. Chiều ngược lại không có: giải ở khu luyện tập không tạo điểm trên lớp.

Bài của chặng thuộc một trong ba phần (`section`): `practice` (luyện tay), `apply` (vận dụng), `challenge` (thử thách, không bắt buộc và không tính vào điều kiện qua chặng).

**Qua chặng** khi chặng đang mở và đạt một trong hai:

| `passed_via` | Điều kiện |
|---|---|
| `completed` | Giải ít nhất 80% số bài `practice` + `apply` (làm tròn lên) **và** ít nhất 2 bài `apply`. Chặng 3 + 3 bài thì cần 5/6 |
| `skipped` (vượt chặng) | Giải ít nhất 3 bài `apply` |

Đạt cả hai cùng lúc thì ghi `completed`.

**Mở chặng**: chặng công bố đầu tiên luôn mở. Chặng sau mở khi đã qua chặng **đang công bố** liền trước. Qua một chặng có thể kéo theo nhiều chặng sau nếu bài của chúng đã được giải từ trước.

**Không khoá lại**: chặng đã mở hoặc đã qua thì giữ nguyên khi Admin thêm bài, đổi thứ tự, chèn hay gỡ chặng.

**Khi nào tiến độ được ghi**: ngay sau khi kết quả `accepted` đã lưu, trong một transaction riêng (chờ khoá tối đa 2 giây). Bước này ghi bài đã giải, ngày có lửa rồi xét chặng. Lỗi thì chỉ ghi log, kết quả chấm không bị ảnh hưởng. Phần thiếu được bù khi sinh viên mở bài hôm nay, lộ trình, chặng hoặc đề bài.

## Luật lửa

Mọi "ngày" ở đây là ngày theo giờ Việt Nam, tính theo **giờ nộp** (nộp 23:59, chấm xong 00:05 thì thuộc ngày hôm trước).

**Ngày có lửa** khi có một trong hai:

- đúng một bài **chưa từng giải**, kể cả bài trên lớp (bản sao của bài đã giải không tính thêm);
- đúng **bài ôn** được giao hôm đó hoặc hôm trước, nộp ở khu luyện tập.

**Chuỗi** là số ngày có lửa liên tiếp:

- Lỡ một ngày thì tự dùng một lượt đóng băng của tháng chứa ngày đó; ngày đóng băng giữ chuỗi nhưng không tăng. Mỗi tháng dương lịch 2 lượt, không cộng dồn.
- Hết lượt thì chuỗi về 0, kỷ lục vẫn giữ. Chuỗi đang bằng 0 thì không tốn lượt.
- Hôm nay chưa làm thì chuỗi chưa mất.
- **Đang chờ**: hôm nay hoặc hôm qua có bài `pending`, `processing` hoặc `internal_error` mà nếu đúng thì cho lửa. Ngày đó trung tính: không tăng, không trừ lượt, không làm mất chuỗi.

**Ngày cộng muộn** là ngày được ghi khi nó đã cũ hơn hôm qua (ví dụ Admin chấm lại bài cũ). Khi tính, mỗi ngày muộn được tính hoặc coi như ngày trống, chọn cách cho chuỗi hiện tại dài nhất, rồi còn nhiều lượt nhất, rồi tính nhiều ngày nhất. Nhờ vậy ngày cộng muộn không làm chuỗi ngắn đi. Kỷ lục xét trên mọi cách chọn; lịch luôn hiện mọi ngày có lửa.

Chuỗi, kỷ lục và lượt đóng băng **không lưu**, mà tính lại từ danh sách ngày, nên kết quả về trễ cho một ngày đã bị tính là lỡ thì lượt của ngày đó được trả. Ngày đã có lửa không bao giờ bị xoá.

## Sinh viên

### GET /practice/today — Bài hôm nay và lửa

Bù tiến độ, giao bài ở lần gọi đầu tiên trong ngày (các lần sau giữ nguyên), rồi trả trạng thái lửa.

**Response 200 OK** (`calendar` rút gọn):

```json
{
  "date": "2027-01-15",
  "problem": {"problem_id": 42, "title": "Two Sum", "level": "easy", "source": "stage", "done": false},
  "streak": {
    "current": 3,
    "longest": 7,
    "freezes_left": 1,
    "freezes_per_month": 2,
    "lit_today": false,
    "calendar": [
      {"day": "2027-01-13", "status": "frozen"},
      {"day": "2027-01-14", "status": "lit"},
      {"day": "2027-01-15", "status": "none"}
    ],
    "waiting": null
  }
}
```

| Field | Kiểu | Ghi chú |
|---|---|---|
| date | date | Hôm nay theo giờ Việt Nam |
| problem | object \| null | null khi không có bài nào để giao |
| problem.problem_id, title, level | | Mở bằng `GET /practice/problems/{id}` |
| problem.source | string | `stage`, `extra`, `bank`, `review` (bảng dưới) |
| problem.done | bool | Đã xong trong hôm nay. Bài `review`: có bài nộp đúng ở khu luyện tập hôm nay; bài khác: được giải lần đầu hôm nay, kể cả qua bản sao trên lớp |
| streak.current, longest | int | Chuỗi hiện tại, kỷ lục |
| streak.freezes_left, freezes_per_month | int | Lượt còn của tháng này, và số lượt mỗi tháng (2) |
| streak.lit_today | bool | Hôm nay đã có lửa |
| streak.calendar | array | Đúng 30 ngày, cũ → mới, cuối là hôm nay. `status`: `lit`, `pending` (đang chờ kết quả), `frozen`, `none` |
| streak.waiting | string \| null | `grading` (đang chấm) hoặc `failed` (chỉ còn bài lỗi hệ thống); có cả hai thì `grading`. null khi không có ngày nào chờ, hoặc mọi ngày chờ đã có lửa |

**Chọn bài**: chỉ lấy bài ngân hàng bật luyện tập và có testcase, theo nguồn đầu tiên còn bài.

| `source` | Bài |
|---|---|
| `stage` | Bài `practice`, rồi `apply` chưa giải của chặng xa nhất đã mở mà chưa qua |
| `extra` | Bài chưa giải còn lại ở các chặng đã mở: `challenge` trước, rồi `practice`/`apply` còn sót |
| `bank` | Bài chưa giải không thuộc chặng nào (cả nháp). Bắt đầu từ level cao nhất đã giải ít nhất 3 bài (chưa có thì `easy`), hết thì lên level khó hơn, rồi xuống level dễ hơn. Bỏ bài có bản sao chưa hết hạn ở lớp sinh viên đang học |
| `review` | Bài đã giải, để ôn lại: ưu tiên bài giải từ 30 ngày trước trở lên, rồi bài lâu chưa được giao ôn, rồi bài giải lâu nhất |

Nguồn `stage`, `extra`, `bank` bỏ qua bài còn bài nộp đang chấm từ hôm trước (hoặc lỗi hệ thống nộp hôm qua); `review` chỉ bỏ bài đang chấm từ hôm trước.

Mọi nguồn đều bỏ bài có bản sao trong bài kiểm tra chưa đóng (kể cả chưa mở) của lớp sinh viên đang học, để không giao trước đề thi. Bài đã giao trong ngày rồi mới được thêm vào đề thì giữ tới hết ngày.

**Đổi bài trong ngày** khi:

- bài chưa xong mà bị tắt hoặc mất testcase, trừ khi có bài nộp hôm nay đang chấm (bài ôn: kể cả lỗi hệ thống);
- bài (không phải bài ôn) hoá ra đã được giải từ hôm trước, do bài nộp hôm trước giờ mới chấm xong;
- Admin xoá bài.

Gỡ bài khỏi chặng không đổi bài đã giao.

### GET /practice/roadmap — Lộ trình

**Response 200 OK**: `{ "stages": [...], "current_stage_id": int | null }`. Chỉ gồm chặng đang công bố, theo thứ tự. Mảng rỗng khi chưa công bố chặng nào.

| Field của mỗi chặng | Kiểu | Ghi chú |
|---|---|---|
| stage_id, position | int | `position` tính cả chặng nháp nên có thể không liên tục. Muốn hiện "Chặng 1, 2, 3" thì đếm theo thứ tự trong mảng |
| title_vi, title_en, summary_vi, summary_en | string | |
| status | string | `locked`, `unlocked`, `passed` |
| passed_via | string \| null | `completed`, `skipped`; null khi chưa qua |
| required_total, required_solved | int | Số bài `practice` + `apply`, và số bài trong đó đã giải |
| apply_solved | int | Số bài `apply` đã giải |

`current_stage_id` là chặng `unlocked` xa nhất; null khi đã qua hết hoặc chưa có chặng nào.

### GET /practice/stages/{stage_id} — Chi tiết chặng

**Response 200 OK**: các field ở trên, thêm `reading_vi`, `reading_en` (markdown) và `problems` (`problem_id`, `title`, `level`, `section`, `solved`, `tags`), xếp `practice` → `apply` → `challenge`, trong mỗi phần theo thứ tự Admin đặt.

| Status | Khi nào |
|---|---|
| 403 | `STAGE_LOCKED`: chặng còn khoá |
| 404 | Chặng không tồn tại hoặc là bản nháp |

### Quyền vào bài

Sinh viên vào được một bài ngân hàng khi có một trong ba điều kiện, còn lại trả 404:

- bài thuộc chặng **đang công bố và đã mở với họ**;
- họ **đã từng nộp chính bài đó** ở khu luyện tập;
- bài là **bài hôm nay** của họ, được giao hôm nay hoặc hôm qua, và còn bật luyện tập.

Áp dụng cho ba endpoint dưới đây.

**Đang thi thì khoá bài gốc.** Khi sinh viên có lượt thi chưa nộp mà đề chứa bản sao của bài này, xem đề, chạy thử, nộp, xem chi tiết bài nộp cũ, chấm lại và AI review đều trả 409 `PROBLEM_IN_EXAM`. Nộp bài thi xong thì vào lại được. Nhờ vậy không ai dùng khu luyện tập để biết trước kết quả testcase ẩn của đề.

### GET /practice/problems/{problem_id} — Đề bài

**Response 200 OK**

| Field | Kiểu | Ghi chú |
|---|---|---|
| id, title, description, constraints, level, time_limit_seconds, total_number_testcase, tags | | Như đề trên lớp |
| hint | string \| null | API trả nguyên văn; việc che tới khi sinh viên bấm mở là của giao diện |
| complexity | string \| null | null tới khi sinh viên đã giải bài |
| starter_codes, supported_languages | object, string[] | Sinh từ chữ ký hàm |
| testcases | array | **Chỉ testcase mẫu** |
| stage_id | int \| null | Chặng chứa bài; null nếu bài không ở chặng nào đang mở với sinh viên |
| solved | bool | |

Bài đã tắt luyện tập vẫn xem được, nhưng không chạy thử và nộp được.

### POST /practice/problems/{problem_id}/run — Chạy thử

**Request body**: `{ "language": string, "code": string }`. Code không rỗng, tối đa `MAX_CODE_BYTES` (64 KB).

**Response 200 OK**: `RunResponse` như chạy thử trên lớp. Chỉ chạy testcase mẫu, không tạo bài nộp.

| Status | Khi nào |
|---|---|
| 404 | Không có quyền vào bài |
| 409 | Bài đang tắt luyện tập; chưa có testcase mẫu; sinh viên đang có một lượt chạy thử khác (tính chung với chạy thử trên lớp) |
| 422 | Code rỗng hoặc quá dài; `UNSUPPORTED_LANGUAGE` |
| 503 | `JUDGE_BUSY`: đã đủ `PRACTICE_RUN_CONCURRENCY` lượt; `JUDGE_UNAVAILABLE`: không gọi được Judge0 |

### POST /practice/problems/{problem_id}/submissions — Nộp bài

**Request body**: như chạy thử.

**Response 202 Accepted**: `{ "submission_id": int, "status": "pending" }`. Theo dõi kết quả bằng `GET /submissions/{submission_id}/result`.

| Status | Khi nào |
|---|---|
| 404 | Không có quyền vào bài |
| 409 | Bài đang tắt luyện tập; chưa có testcase; sinh viên có bài luyện tập khác vừa nộp đang được chấm |
| 422 | Như chạy thử |

Mỗi sinh viên chỉ có một bài luyện tập mới nộp được chấm tại một thời điểm, tính trên mọi bài. Giới hạn này:

- tách khỏi bài nộp trên lớp;
- hết hiệu lực sau `PENDING_TTL_MINUTES` (mặc định 10 phút) kể từ lúc bài vào hàng đợi;
- bỏ qua bài đang được **chấm lại**, để đợt chấm lại của Admin không chặn sinh viên nộp bài mới.

### GET /practice/submissions — Lịch sử nộp bài

| Query | Kiểu | Mặc định | Ghi chú |
|---|---|---|---|
| problem_id | int | null | Chỉ lấy bài nộp của bài này. Không phải bài ngân hàng thì 404 |
| page | int | 1 | >= 1 |
| page_size | int | 20 | 1–100 |

**Response 200 OK**: `items`, `total`, `page`, `page_size`, mới nhất trước. Mỗi item gồm `id`, `problem_id`, `problem_title`, `language`, `status`, `passed_count`, `total_testcases`, `submitted_datetime`. `total_testcases` là số testcase **lúc chấm**; chưa chấm xong thì là số testcase hiện tại của đề.

### GET /practice/submissions/{submission_id} — Chi tiết bài nộp

**Response 200 OK**: các field của một item, thêm:

| Field | Ghi chú |
|---|---|
| submitted_code, compile_output | |
| testcases | Chỉ testcase mẫu, kèm `status`, `time` |
| testcase_results | Trạng thái và thời gian của mọi testcase, không kèm dữ liệu |
| testcases_changed | `true` khi testcase của đề đã đổi sau lần gần nhất bài vào hàng đợi. Khi đó `testcase_results` rỗng, `status` từng testcase là null; chỉ còn tổng số đạt là đáng tin |

**404** khi bài nộp không tồn tại, của người khác, hoặc là bài nộp trên lớp.

### POST /practice/submissions/{submission_id}/regrade — Chấm lại bài lỗi hệ thống

Sinh viên tự chấm lại bài của mình ở trạng thái `internal_error`. Giờ nộp giữ nguyên.

**Response 202 Accepted**: `{ "submission_id": int, "status": "pending" }`.

| Status | Khi nào |
|---|---|
| 404 | Không phải bài nộp luyện tập của mình |
| 409 | Bài không ở trạng thái `internal_error`; đề không còn testcase; sinh viên có **bất kỳ** bài luyện tập nào đang chấm (kể cả bài đang chấm lại) và chưa quá `PENDING_TTL_MINUTES` kể từ lúc vào hàng đợi |

Chấm lại vẫn chạy khi bài đã tắt luyện tập.

### API dùng chung với bài trên lớp

- `GET /submissions/{submission_id}/result`: theo dõi kết quả.
- `POST /ai/review/{submission_id}` và `GET /ai/review/{submission_id}/usage`: xem [api-design-ai-review.md](api-design-ai-review.md).

## Admin: quản lý lộ trình

Các endpoint trả về một chặng dùng chung `AdminStageResponse`:

| Field | Ghi chú |
|---|---|
| stage_id, position, title_vi/en, summary_vi/en, reading_vi/en | |
| status | `draft`, `published` |
| items | `problem_id`, `title`, `level`, `section`, `practice_enabled`, `total_number_testcase` |
| publish_issues | Điều kiện công bố còn thiếu; rỗng là công bố được |

Mỗi phần tử `publish_issues` có `code`, `current`, `required`, `problem_id` (field không liên quan là null). Giao diện dịch theo `code`:

| `code` | Nghĩa |
|---|---|
| `MISSING_PRACTICE`, `MISSING_APPLY` | Chưa đủ 3 bài `practice` / 3 bài `apply` (`current`, `required`) |
| `MISSING_READING_VI`, `MISSING_READING_EN` | Thiếu bài đọc |
| `PROBLEM_DISABLED` | Bài `problem_id` đang tắt luyện tập |
| `PROBLEM_NO_TESTCASE` | Bài `problem_id` chưa có testcase |

Mọi thao tác sửa lộ trình khoá các chặng, nên hai Admin sửa cùng lúc thì chạy lần lượt. Sinh viên vẫn mở được chặng trong lúc đó.

| Endpoint | Việc | Response |
|---|---|---|
| `GET /admin/roadmap/stages` | Mọi chặng, cả nháp, theo thứ tự | 200, mảng |
| `POST /admin/roadmap/stages` | Tạo chặng nháp ở cuối lộ trình | 201 |
| `PATCH /admin/roadmap/stages/{stage_id}` | Sửa tiêu đề, mô tả, bài đọc | 200 |
| `DELETE /admin/roadmap/stages/{stage_id}` | Xoá chặng nháp chưa ai mở | 204 |
| `PATCH /admin/roadmap/stages/reorder` | Đổi thứ tự | 200, mảng |
| `PUT /admin/roadmap/stages/{stage_id}/items` | Thay toàn bộ bài của chặng | 200 |
| `POST /admin/roadmap/stages/{stage_id}/publish` | Công bố | 200 |
| `POST /admin/roadmap/stages/{stage_id}/unpublish` | Đưa về nháp | 200 |
| `GET /admin/roadmap/health` | Tình trạng lộ trình | 200 |
| `POST /admin/practice/problems/{problem_id}/rejudge` | Chấm lại bài nộp chưa đạt | 200 |

Endpoint có `stage_id` trả 404 khi chặng không tồn tại.

### POST và PATCH chặng

| Field | POST | PATCH |
|---|---|---|
| title_vi, title_en | Bắt buộc, 1–255 ký tự, không chỉ gồm khoảng trắng | Bỏ field thì giữ nguyên; gửi null hoặc rỗng thì 422 |
| summary_vi/en, reading_vi/en | Mặc định rỗng | Bỏ field hoặc gửi null thì giữ nguyên; gửi `""` để xoá |

PATCH xoá bài đọc của chặng đang công bố: 409.

### DELETE chặng

409 khi chặng đang công bố, hoặc đã có sinh viên mở (kể cả khi đã gỡ về nháp). Xoá xong thì các chặng còn lại được đánh số lại.

### PATCH /admin/roadmap/stages/reorder

**Request body**: `{ "order": [stage_id, ...] }`, gồm **mọi** chặng hiện có (cả nháp), mỗi chặng đúng một lần. Thiếu, thừa hoặc lặp: 422 `INVALID_FORMAT`.

### PUT /admin/roadmap/stages/{stage_id}/items

**Request body**: `{ "items": [{ "problem_id": int, "section": "practice" | "apply" | "challenge" }] }`. Thứ tự trong mảng là thứ tự trong chặng.

| Status | Khi nào |
|---|---|
| 404 | Có bài không thuộc ngân hàng đề |
| 409 | Có bài đã thuộc chặng khác (mỗi bài chỉ ở một chặng); hoặc chặng đang công bố mà danh sách mới không còn đủ điều kiện công bố |
| 422 | Một bài xuất hiện hai lần; `section` không hợp lệ |

Lỗi thì danh sách cũ giữ nguyên. Bớt bài không xoá tiến độ của sinh viên.

### Công bố và gỡ

- **publish**: cần ít nhất 3 bài `practice`, 3 bài `apply`, bài đọc cả hai ngôn ngữ, mọi bài bật luyện tập và có testcase. Thiếu thì 409, `message` kể đủ các điều kiện thiếu. Bài `challenge` không bắt buộc. Chặng đã công bố thì giữ nguyên, trả 200.
- **unpublish**: sinh viên không thấy chặng nữa, tiến độ vẫn giữ. Chặng sau được xét theo chặng công bố liền trước còn lại.

> **Cẩn thận khi gỡ tạm, công bố không theo thứ tự hoặc đổi thứ tự.** Ba việc sau mở chặng kế cho sinh viên và **không khoá lại được**, kể cả khi sau đó công bố đủ các chặng:
>
> - Gỡ tạm một chặng: sinh viên đã qua chặng trước nó được mở luôn chặng sau nó. Gỡ chặng đầu tiên thì chặng công bố kế tiếp mở cho mọi sinh viên.
> - Công bố chặng sau trước chặng trước: chặng sau thành chặng liền kề hoặc chặng đầu tiên, nên mở sớm.
> - Đổi thứ tự hai chặng đang công bố, dù đảo lại ngay: chặng được đưa lên trước, hoặc chặng ngay sau hai chặng này, có thể mở cho sinh viên vào đúng lúc đó.
>
> Việc mở chặng xảy ra khi sinh viên vào khu luyện tập hoặc có bài được chấm đúng trong lúc đó. Nên công bố lần lượt từ chặng đầu, và sửa chặng ngay khi đang công bố thay vì gỡ tạm.

### GET /admin/roadmap/health

| Field | Ghi chú |
|---|---|
| stages | Mỗi chặng (cả nháp): `stage_id`, `title_vi`, `title_en`, `publish_issues` |
| eligible_problems | Số bài ngân hàng bật luyện tập và có testcase, kể cả bài chưa nằm trong chặng nào |
| low_problem_students | Số sinh viên đã mở ít nhất một chặng và còn dưới 7 bài như trên chưa giải |

### POST /admin/practice/problems/{problem_id}/rejudge

Dùng sau khi sửa testcase sai. Đưa vào hàng đợi mọi bài nộp luyện tập của bài này trừ bài đang chấm, bài `accepted`, và bài của sinh viên **đã giải** (kể cả giải qua bản sao trên lớp). Giờ nộp giữ nguyên.

Bài đúng sau khi chấm lại cho lửa theo giờ nộp ban đầu (là ngày cộng muộn nếu cũ hơn hôm qua).

**Response 200 OK**: `{ "queued": int }`, có thể bằng 0. 404 khi không phải bài ngân hàng; 409 khi bài không có testcase.

Trước khi chấm lại nhiều bài, đọc mục "Vận hành".

## Hàng đợi chấm và cấu hình

Bài luyện tập có nhóm worker và hạn mức chạy thử riêng, để lúc đông người luyện tập không làm chậm bài trên lớp.

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `PRACTICE_GRADING_WORKERS` | 1 (tối thiểu 1) | Số bài luyện tập chấm song song |
| `PRACTICE_RUN_CONCURRENCY` | 4 (tối thiểu 1) | Số lượt chạy thử luyện tập cùng lúc; vượt thì 503 `JUDGE_BUSY` |

`GRADING_WORKERS + PRACTICE_GRADING_WORKERS` không nên vượt `COUNT` (số worker) trong `judge0.conf`; file mẫu đặt 3 + 1 cho `COUNT=4`. `COUNT` tối thiểu là 2, để trống thì Judge0 1.13.1 dùng `2*nproc`. Nếu vượt, bài luyện tập và bài trên lớp tranh nhau worker của Judge0. Backend không tự kiểm tra điều này.

## Vận hành

- **Tăng `PRACTICE_GRADING_WORKERS` trước khi chấm lại đợt lớn** và tạm giảm `GRADING_WORKERS` tương ứng để tổng không vượt `COUNT`. Ví dụ `COUNT=4`: đổi 3 + 1 thành 2 + 2 trong `.env`, chạy `docker compose up -d backend` ở thư mục deploy của máy production, `/opt/chamcode` (`restart` không đọc lại `.env`; chạy local thì tắt và mở lại `uvicorn`), chấm xong thì trả về 3 + 1. Nên làm lúc không có lớp sắp hết hạn nộp, vì bài trên lớp chấm chậm hơn. Hàng đợi vào trước ra trước, nên với một worker:
  - bài sinh viên mới nộp phải chờ hết đợt chấm lại;
  - Admin **không sửa được testcase** và giới hạn thời gian của bài đó cho tới khi chấm xong;
  - bài chờ quá `PENDING_TTL_MINUTES` vẫn được chấm, nhưng nếu Judge0 lỗi đúng lúc đó thì về `internal_error` ngay, không tự thử lại. Khi đó gọi rejudge lần nữa.
- **Bài kẹt ở `pending`/`processing`** (ví dụ mất kết nối DB đúng lúc lưu kết quả) khoá việc sửa testcase của bài đó **cho tới khi backend khởi động lại**: lúc khởi động, backend đưa mọi bài dở dang vào lại đúng hàng đợi. `PENDING_TTL_MINUTES` chỉ thôi chặn sinh viên nộp bài mới, không mở khoá việc sửa testcase. Tìm bài kẹt:

  ```sql
  SELECT s.submission_id, s.problem_id, s.status, coalesce(s.queued_at, s.submitted_datetime) AS queued
  FROM submission s JOIN problem p USING (problem_id)
  WHERE p.lesson_id IS NULL AND p.exam_id IS NULL AND s.status IN ('pending', 'processing')
  ORDER BY queued;
  ```

- **Migration và nạp dữ liệu cũ**: xem [deploy-ec2-cd.md](deploy-ec2-cd.md), mục 9.3.

## Lưu trữ trong database

Migration `d7e8f9a0b1c2` (lộ trình) và `e8f9a0b1c2d3` (lửa, bài hôm nay). Sơ đồ: [diagrams/erd.puml](diagrams/erd.puml).

| Bảng / cột | Nội dung | Khi xoá |
|---|---|---|
| `roadmap_stage` | Chặng: thứ tự, tiêu đề, mô tả, bài đọc, trạng thái | |
| `roadmap_item` | Bài của chặng; `problem_id` unique | Xoá chặng: xoá theo. Xoá bài: bị chặn |
| `problem_solve` | Khoá (`student_id`, `problem_id`); `problem_id` là bài nguồn nếu giải ở bản sao; `first_solved_at` là **giờ nộp** của bài đúng sớm nhất | Xoá bài: xoá theo |
| `student_stage` | Khoá (`student_id`, `stage_id`); lúc mở, lúc qua, cách qua | Xoá chặng: xoá theo |
| `streak_day` | Khoá (`student_id`, `day`); `kind` là `solved` hoặc `review` (`solved` thắng); `late` là ngày cộng muộn | Không gắn với bài, nên xoá bài hay khoá học không mất lửa |
| `daily_problem` | Khoá (`student_id`, `day`); `problem_id`, `source` | Xoá bài: xoá theo, lần mở sau giao bài khác |
| `problem.source_problem_id`, `practice_enabled`, `testcases_updated_at` | Xem [api-design-problem.md](api-design-problem.md) | Xoá bài nguồn: `source_problem_id` về null |
| `submission.total_testcases`, `queued_at` | Xem [api-design-submission.md](api-design-submission.md) | |

`problem_solve.counts_for_streak`: bài giải này có cho lửa không. `false` với mọi bài giải trước khi có tính năng lửa. Khi xoá bài ngân hàng hoặc đổi chữ ký, ghi nhận được chuyển sang các bản sao và chỉ bản sao có giờ nộp đúng bằng `first_solved_at` giữ cờ này, để không thêm ngày lửa.

## Hạn chế đã biết

- Khi lộ trình **chưa có chặng nào**, hai request tạo chặng đầu tiên cùng lúc có thể cùng nhận `position = 1`, vì chưa có dòng nào để khoá. Thứ tự vẫn ổn định theo `stage_id`; đổi thứ tự một lần là đánh số lại.
- Admin đổi chữ ký của bài ngân hàng đúng lúc tiến độ của một sinh viên đang được ghi thì bài đó có thể vẫn được tính là đã giải với sinh viên này.
- Bài trong lộ trình có thể được giảng viên giao trên lớp. API danh sách và chi tiết đề trả `in_roadmap` để tránh dùng những bài này làm bài kiểm tra.
- Khoá bài gốc chỉ áp dụng trong lúc đang thi. Đề cho **nhiều lượt** thì giữa hai lượt, sinh viên từng vào được bài gốc có thể luyện nó trước khi thi lại. Muốn tránh thì cho một lượt, hoặc dùng bài tạo riêng cho đề.

## Chưa triển khai

Giai đoạn 2 trong bản đề xuất: lửa cá nhân, bài hôm nay (`GET /practice/today`) và các bảng `streak_day`, `daily_problem`.
- Bài lỗi hệ thống chỉ giữ ngày của nó ở trạng thái đang chờ tới hết ngày hôm sau. Chấm lại muộn hơn mà đúng thì ngày đó được cộng muộn.
- Bài ôn có thể làm lại bằng code cũ. Chỉ xảy ra khi đã hết bài mới.
