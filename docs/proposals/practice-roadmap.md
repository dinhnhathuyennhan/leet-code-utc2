# Đề xuất: khu luyện tập theo lộ trình, giữ lửa và bài hôm nay

Trạng thái (01/01/2027): **backend của giai đoạn 1 và 2 đã có code**. Bản này đã sửa theo một vòng review độc lập (mục 14).

| Phần | Trạng thái |
|---|---|
| Giai đoạn 1: backend, DB, docs | Đã có code |
| Giai đoạn 1: giao diện | Đã có code, chờ kiểm tra với backend thật |
| Nội dung các chặng | Đang làm |
| Giai đoạn 2: backend, DB, docs | Đã có code |
| Giai đoạn 2: giao diện | Đang làm |

Đây là bản thiết kế lúc đề xuất. Hành vi thật của backend nằm ở [api-design-practice.md](../api-design-practice.md) và [use-cases-practice.md](../use-cases-practice.md). Những chỗ code khác hoặc rõ hơn bản này:

- Bài hôm nay đã tắt luyện tập thì không mở được qua quyền "bài hôm nay" (mục 3.5).
- Đang chờ chấm (mục 4) gồm cả `internal_error`; ngày đó không tăng chuỗi và không trừ lượt.
- Bài hôm nay còn được đổi khi hoá ra đã giải từ hôm trước (mục 5).
- Admin đổi chữ ký bài ngân hàng cũng cắt liên kết với mọi bản sao (mục 3.4 chỉ nêu giảng viên đổi bản sao).
- Bài đang được chấm lại không chặn sinh viên nộp bài mới (mục 7 nêu tối đa một bài đang chấm); chiều ngược lại vẫn chặn.
- `recompute_stages` (mục 3.3) duyệt một lượt theo thứ tự thay vì lặp, kết quả như nhau.

## 1. Mục đích

Ngân hàng đề hiện chỉ là nơi giảng viên lấy bài để giao. Sinh viên không tự luyện được: muốn nộp bài phải đang học khoá có bài đó (`_get_student_problem`, `backend/app/modules/submissions/judge0/service.py`).

Mục tiêu, theo thứ tự ưu tiên:

1. **Lộ trình** giúp sinh viên luyện tay và hiểu cấu trúc dữ liệu, giải thuật theo thứ tự hợp lý.
2. **Lửa cá nhân** tạo thói quen luyện hằng ngày.
3. **Bài hôm nay** để sinh viên không phải tự chọn bài.

**Không làm trong đợt này:** lửa đôi, XP, huy hiệu, xếp hạng; chặng danh sách liên kết và cây (cần `ListNode`/`TreeNode` ở máy chấm); trang theo dõi luyện tập cho giảng viên; thông báo đẩy hoặc email.

**Không được xảy ra:**

- Kết quả luyện tập ảnh hưởng tới điểm môn học.
- Sinh viên mất lửa vì lỗi của hệ thống.
- Luyện tập làm hỏng hoặc làm chậm việc chấm bài trên lớp.

## 2. Các cách đã cân nhắc

| Cách | Vì sao chọn / không chọn |
|---|---|
| **A. Khu luyện tập riêng** (đã chọn) | Kiểm soát được thứ tự học, tách khỏi điểm. Đổi lại phải thêm bảng, luồng nộp riêng và trang quản lý |
| B. Khoá học "Luyện tập" ẩn | Dùng lại nhiều code nhưng lẫn vào danh sách khoá học, bảng điểm, hạn nộp |
| C. Tự sinh theo tag và level | Nhanh nhất nhưng không kiểm soát được thứ tự học |

## 3. Lộ trình

### 3.1. Mười một chặng

| # | Chặng | Trọng tâm | Tag chính |
|---|---|---|---|
| 1 | Khởi động | Vòng lặp, điều kiện, toán, mô phỏng | `math`, `simulation` |
| 2 | Mảng và chuỗi | Duyệt, đếm, biến đổi tại chỗ. Bài đọc dạy cách tính độ phức tạp | `array`, `string` |
| 3 | Bảng băm | Đổi bộ nhớ lấy tốc độ | `hash-table` |
| 4 | Sắp xếp | Tự viết các thuật toán cơ bản, rồi dùng sắp xếp để đơn giản hoá | `sorting` |
| 5 | Hai con trỏ | Tận dụng dữ liệu đã sắp xếp | `two-pointers` |
| 6 | Tìm kiếm nhị phân | Thu hẹp phạm vi | `binary-search` |
| 7 | Ngăn xếp và hàng đợi | Chọn cấu trúc theo thứ tự xử lý | `stack`, `queue` |
| 8 | Đệ quy và chia để trị | Chia thành bài nhỏ hơn, gồm merge sort và quick sort | `recursion` |
| 9 | Đồ thị | BFS dùng hàng đợi, DFS dùng đệ quy | `graph` |
| 10 | Tham lam | Chọn tối ưu từng bước, khi nào cách này sai | `greedy` |
| 11 | Quy hoạch động | Lưu và dùng lại kết quả con | `dynamic-programming` |

Đồ thị biểu diễn bằng `int[][]` nên chấm được với hệ kiểu hiện tại. Tag chỉ để tham khảo; **bài nào thuộc chặng nào do Admin quyết định**.

### 3.2. Bên trong một chặng

| Phần | Số bài tối thiểu | Bắt buộc | Ý nghĩa |
|---|---|---|---|
| Hiểu | 1 bài đọc | Không chặn | Khi nào dùng, code mẫu, độ phức tạp |
| Luyện tay (`practice`) | 3 bài dễ | Có | Áp dụng thẳng |
| Vận dụng (`apply`) | 3 bài vừa | Có | Tự nhận ra cách dùng |
| Thử thách (`challenge`) | 1 bài khó | Không | Mở rộng |

Một bài chỉ nằm trong một chặng.

### 3.3. Luật qua chặng

Sinh viên qua một chặng **đang mở** khi đạt một trong hai:

- **Hoàn thành:** đúng ít nhất 80% số bài bắt buộc (làm tròn lên) **và** ít nhất 2 bài Vận dụng. Với 3 + 3 bài thì cần 5/6.
- **Vượt chặng:** đúng 3 bài Vận dụng, không cần làm Luyện tay.

**Mở chặng:** chặng công bố đầu tiên luôn mở. Chặng sau mở khi đã qua chặng liền trước, chỉ tính các chặng **đang công bố**.

**Không khoá lại:** chặng đã mở hoặc đã qua thì giữ nguyên, kể cả khi Admin thêm bài, đổi thứ tự hoặc chèn chặng mới. Điều này cần cho đợt sau, khi chèn chặng danh sách liên kết và cây vào giữa.

**Cách xét:** một hàm `recompute_stages(student)` tính lại toàn bộ từ các bài đã giải và các chặng đang công bố, lặp tới khi không mở thêm được chặng nào. Chạy nhiều lần vẫn ra một kết quả. Gọi sau mỗi lần chấm đúng **và** mỗi khi mở lộ trình hoặc bài hôm nay. Nhờ vậy sinh viên không bị kẹt khi đã giải hết bài của chặng từ trước, khi chặng mới được công bố sau, hoặc khi Admin bớt bài.

### 3.4. "Đã giải" nghĩa là gì

Có ít nhất một bài nộp `accepted`. Điểm giảng viên sửa tay không tính.

Bài trên lớp là bản sao của bài ngân hàng nhưng hiện không lưu nguồn. Thêm `problem.source_problem_id`, **chỉ trỏ tới bài ngân hàng**. Giải bản sao thì khu luyện tập tính là đã giải bài gốc, và không nhận lửa hai lần. Giảng viên đổi chữ ký hoặc testcase của bản sao thì xoá liên kết này, vì đó đã là bài khác.

Chiều ngược lại không có: giải ở khu luyện tập không tạo điểm trên lớp.

### 3.5. Bài nào được luyện

Mọi endpoint luyện tập **bắt buộc bài có `lesson_id` rỗng**. Nếu không, bài nộp sẽ lọt vào bảng điểm của lớp, vì `best_grade_scores` lấy theo `problem_id`.

Thêm cờ `problem.practice_enabled`, mặc định **bật**, để Admin tắt những bài cần giữ kín. Mặc định bật thì Admin quên cũng không làm thiếu bài hôm nay.

Sinh viên mở, chạy thử và nộp được bài khi bài đó thoả một trong các điều kiện sau, còn lại trả 404:

- thuộc chặng đang công bố và đang mở với họ;
- là bài hôm nay của họ, hôm nay hoặc hôm qua;
- họ đã từng nộp bài đó ở khu luyện tập.

Testcase ẩn không bao giờ trả về. `complexity` chỉ trả về sau khi đã giải. `hint` được che trên giao diện cho tới khi sinh viên bấm mở. Dùng schema riêng cho khu luyện tập, không dùng lại response của lớp học.

**Rủi ro lộ đề:** bài nằm trong lộ trình thì sinh viên có thể gặp trước khi được giao trên lớp. Trang chọn bài của giảng viên hiện nhãn "đang mở cho luyện tập" để họ tránh dùng làm bài kiểm tra.

## 4. Lửa cá nhân

- **Ngày có lửa:** ngày (giờ Việt Nam, tính theo **giờ nộp**) sinh viên nộp đúng một bài chưa từng giải, tính cả bài trên lớp; hoặc nộp đúng bài ôn lại được giao hôm đó hay hôm trước.
- **Bỏ lỡ một ngày:** tự dùng một lượt đóng băng. Mỗi tháng dương lịch có 2 lượt, không cộng dồn, trừ vào tháng của ngày bị lỡ. Ngày đóng băng giữ chuỗi nhưng không tăng.
- **Hết lượt:** chuỗi về 0, kỷ lục vẫn giữ. Lượt đã dùng không hoàn lại. Chuỗi đang bằng 0 thì không tốn lượt.
- **Hôm nay chưa làm:** chuỗi chưa mất, giao diện hiện lửa "chưa thắp".
- **Đang chờ chấm:** hôm nay hoặc hôm qua có bài đang chấm thì API báo riêng, giao diện không hiện mất lửa hay trừ lượt.

Chuỗi **không lưu thành con số** mà tính lại từ danh sách ngày có lửa, nên kết quả về trễ vẫn đúng. Ngày tính ở Python bằng `VN_TZ`, vì test chạy trên SQLite.

Ngày đã có lửa thì không bị lấy lại. Nếu chấm lại làm thời điểm giải lùi về ngày sớm hơn thì **cộng thêm** ngày đó.

**Ngày cộng muộn không được làm chuỗi ngắn đi.** Một ngày cũ được thêm vào có thể làm các ngày trống sau nó ăn hết lượt đóng băng. Vì vậy ngày ghi khi đã cũ hơn hôm qua được đánh dấu `late`, và khi tính chuỗi, mỗi ngày `late` được tính hoặc bỏ sao cho chuỗi dài nhất (bằng nhau thì giữ nhiều lượt hơn, rồi tính nhiều ngày hơn).

## 5. Bài hôm nay

Chọn khi sinh viên mở lần đầu trong ngày, giữ nguyên tới hết ngày. Mọi nguồn chỉ lấy bài ngân hàng bật `practice_enabled` và có testcase:

1. Bài bắt buộc chưa giải ở chặng đang mở xa nhất chưa qua, theo thứ tự trong chặng.
2. Bài thử thách, rồi bài bắt buộc còn sót, ở các chặng đã mở.
3. Bài chưa giải không nằm trong chặng nào. Bắt đầu từ level cao nhất mà sinh viên đã giải ít nhất 3 bài (chưa có thì từ dễ), hết thì lên level khó hơn, hết nữa thì quay về level dễ hơn. Bỏ qua bài có bản sao chưa hết hạn ở lớp sinh viên đang học.
4. Bài ôn lại: ưu tiên bài giải từ 30 ngày trước trở lên; không có thì lấy bài đã giải lâu nhất. Trong mỗi nhóm, chọn bài lâu chưa được giao ôn nhất.

Nguồn 4 bảo đảm ai đã giải ít nhất một bài ngân hàng thì ngày nào cũng có bài, nên **không cần luật "ngày miễn"** như bản nháp.

Bài bị xoá hoặc bị tắt giữa ngày khi sinh viên chưa làm xong thì chọn bài khác. Chặng bị gỡ thì bài đã giao vẫn mở được tới hết ngày hôm sau.

**Chấp nhận:** bài ôn lại có thể bị dán lại code cũ. Trường hợp này chỉ xảy ra khi đã hết bài mới, nên không chặn.

## 6. Dữ liệu

Một migration cho mỗi giai đoạn, nối vào head hiện tại.

**Giai đoạn 1**

| Bảng / cột | Nội dung | Khi xoá bài / chặng |
|---|---|---|
| `problem.source_problem_id` | FK `problem`, nullable | SET NULL |
| `problem.practice_enabled` | bool, mặc định true | |
| `submission.total_testcases` | Tổng testcase lúc chấm, nullable | |
| `submission.queued_at` | Lần gần nhất vào hàng đợi, nullable | |
| `problem.testcases_updated_at` | Lần gần nhất sửa testcase, nullable | |
| `roadmap_stage` | `stage_id`, `position`, `title_vi/en`, `summary_vi/en`, `reading_vi/en` (markdown), `status` (`draft`/`published`) | |
| `roadmap_item` | `stage_id`, `problem_id` (unique), `section`, `position` | Bài: RESTRICT, service báo 409. Chặng: CASCADE |
| `problem_solve` | PK (`student_id`, `problem_id`), `first_solved_at` (giờ nộp), `counts_for_streak`. `problem_id` là bài nguồn nếu có | CASCADE |
| `student_stage` | PK (`student_id`, `stage_id`), `unlocked_at`, `passed_at`, `passed_via` (`completed`/`skipped`) | CASCADE |

**Giai đoạn 2**

| Bảng | Nội dung | Khi xoá bài |
|---|---|---|
| `streak_day` | PK (`student_id`, `day`), `kind` (`solved`/`review`), `late` | Không liên quan |
| `daily_problem` | PK (`student_id`, `day`), `problem_id`, `source` | CASCADE, rồi chọn lại |

CASCADE ở `problem_solve` là bắt buộc: thiếu nó thì xoá cưỡng bức khoá học luôn thất bại với thông báo sai "vừa có bài nộp mới". `streak_day` không gắn với bài nên xoá khoá học không làm mất lửa.

**Trùng khoá thì gộp, không bỏ qua:** `first_solved_at` lấy giá trị sớm hơn; `kind` ưu tiên `solved`.

**Dữ liệu cũ:**

- Nối bản sao cũ với bài ngân hàng bằng `problem_content_identity` (`backend/app/modules/problems/deduplication.py`), chỉ khi khớp đúng một bài.
- Nạp `problem_solve` từ bài nộp `accepted` đã có, với `counts_for_streak = false`, để bài cũ không cho lửa.
- Migration giai đoạn 2 cũng đặt `counts_for_streak = false` cho mọi bài giải trước đó. Lửa của mọi người bắt đầu từ 0.

## 7. Luồng nộp và ghi nhận

Bài nộp luyện tập là `Submission` trỏ thẳng vào bài ngân hàng, dùng lại máy chấm.

**Ghi nhận tiến độ** tách khỏi việc lưu kết quả chấm:

1. `_GradingClaim.finish` lưu và commit kết quả như hiện nay.
2. Chỉ khi lưu thành công và kết quả là `accepted`, mở transaction thứ hai (có `lock_timeout` trên PostgreSQL) để ghi `problem_solve`, `streak_day`, rồi gọi `recompute_stages`.
3. Bước 2 lỗi thì ghi log. Kết quả chấm không bị ảnh hưởng.

**Bù phần thiếu:** một hàm `sync_progress(student)`, gọi ở mọi nơi hiển thị lộ trình hoặc lửa:

- `problem_solve` từ bài nộp `accepted` chưa được ghi nhận;
- ngày `solved` từ `problem_solve` có `counts_for_streak`;
- ngày `review` từ `daily_problem` nguồn ôn lại và bài nộp `accepted` tương ứng;
- `recompute_stages`.

**Hàng đợi:** dùng nhóm worker riêng cho luyện tập (`PRACTICE_GRADING_WORKERS`, mặc định 1) và hạn mức chạy thử riêng (`PRACTICE_RUN_CONCURRENCY`, mặc định 4). Hạn trên lớp là 23:59:59, trùng giờ sinh viên chạy giữ lửa, nên không được dùng chung. Khi khởi động lại, bài dở dang được đưa về đúng nhóm.

**Giới hạn nộp:** mỗi sinh viên có tối đa một bài luyện tập đang chấm. Khoá dòng `user` khi nộp và khi chấm lại để hai request đồng thời không cùng lọt.

**Lỗi hệ thống chấm:** hiện chỉ giảng viên chấm lại được bài `internal_error`. Cho sinh viên chấm lại bài luyện tập của chính mình ở trạng thái này. Thời hạn chờ tính theo `queued_at`; `submitted_datetime` giữ nguyên để lửa đúng ngày.

## 8. Thay đổi ở ngân hàng đề

**Sửa testcase:** hiện bài đã có bài nộp thì không sửa được testcase, nên khi nhiều người luyện thì testcase sai sẽ không sửa được nữa. Nới riêng cho **bài ngân hàng**: cho sửa testcase và giới hạn thời gian, trừ khi có bài nộp đang chấm. Chữ ký vẫn khoá. Bài trong buổi học giữ luật cũ; `_replace_testcases` dùng chung cho cả hai nên phải phân biệt rõ.

Để kết quả cũ không bị lệch:

- Màn hình kết quả và điều kiện AI review dùng `submission.total_testcases`, rỗng thì dùng tổng của bài như hiện nay.
- Bài nộp trước `testcases_updated_at` chỉ hiện tổng số đạt, không hiện từng testcase.
- Ai đã giải thì vẫn được tính.

**Chấm lại sau khi sửa:** Admin chấm lại được các bài nộp luyện tập chưa đạt của một bài, chạy ở hàng đợi luyện tập, giữ giờ nộp. Nhờ vậy người bị chấm sai được trả lại tiến độ và lửa.

**Xoá bài:** 409 khi bài đang nằm trong một chặng. `backend/tools/clear_problems.py` phải xử lý thêm các bảng mới.

## 9. API

Mọi lỗi nghiệp vụ kế thừa `AppError`. Quyền dùng whitelist `require_role`.

**Sinh viên**

| Endpoint | Việc |
|---|---|
| `GET /practice/roadmap` | Các chặng đang công bố, trạng thái, tiến độ |
| `GET /practice/stages/{id}` | Bài đọc và danh sách bài; 403 nếu còn khoá |
| `GET /practice/problems/{id}` | Đề, chỉ testcase mẫu |
| `POST /practice/problems/{id}/run` | Chạy thử |
| `POST /practice/problems/{id}/submissions` | Nộp, trả 202 |
| `GET /practice/submissions`, `GET /practice/submissions/{id}` | Lịch sử (phân trang) và chi tiết của chính mình |
| `POST /practice/submissions/{id}/regrade` | Chấm lại khi `internal_error` |
| `GET /practice/today` (giai đoạn 2) | Bài hôm nay, chuỗi, kỷ lục, lượt đóng băng còn lại, trạng thái chờ chấm, lịch 30 ngày |

Theo dõi kết quả dùng `GET /submissions/{id}/result`; AI review dùng route hiện có.

**Admin**

| Endpoint | Việc |
|---|---|
| `GET/POST /admin/roadmap/stages`, `PATCH/DELETE .../{id}` | Quản lý chặng; chỉ xoá được chặng nháp chưa có sinh viên nào mở |
| `PUT .../{id}/items` | Ghi lại toàn bộ danh sách bài của chặng |
| `PATCH /admin/roadmap/stages/reorder` | Đổi thứ tự |
| `POST .../{id}/publish`, `POST .../{id}/unpublish` | Công bố (đủ số bài tối thiểu, mọi bài bật luyện tập và có testcase, có bài đọc) hoặc gỡ |
| `POST /admin/practice/problems/{id}/rejudge` | Chấm lại bài luyện tập chưa đạt |
| `GET /admin/roadmap/health` | Chặng thiếu bài, số sinh viên còn dưới 7 bài mới |

Bật/tắt `practice_enabled` qua `PATCH /problems/{id}` hiện có. Không tắt được bài đang trong chặng công bố, và không sửa được chặng công bố xuống dưới mức tối thiểu.

## 10. Giao diện

**Sinh viên**, thêm mục "Luyện tập" vào menu:

- **Lộ trình:** bản đồ các chặng, chặng đang học mở sẵn. Giai đoạn 2 thêm lửa và bài hôm nay ở đầu trang và trang Tổng quan.
- **Chặng:** bài đọc và ba nhóm bài.
- **Làm bài:** tách phần soạn code và kết quả từ trang bài tập hiện có để dùng chung, không chép lại.
- **Khoảnh khắc thưởng:** thắp lửa khi có lửa trong ngày, thông báo khi qua chặng. Tôn trọng cài đặt giảm chuyển động.

**Admin:** trang quản lý lộ trình (sắp xếp chặng, chọn bài, soạn bài đọc, cảnh báo thiếu bài).

Mọi chữ có bản tiếng Việt và tiếng Anh.

## 11. Nội dung

Cần khoảng 77 bài (11 × 7) và 11 bài đọc. Chưa biết ngân hàng có bao nhiêu bài phù hợp, nên việc đầu tiên là kiểm kê theo level và tag. Bài thiếu được soạn theo format import hiện có.

Mỗi bài phải:

- có lời giải mẫu chạy đúng toàn bộ testcase trên Judge0;
- có testcase đủ lớn để cách làm chậm bị quá thời gian, nếu chặng dạy cách nhanh hơn;
- chỉ có **một đáp án đúng**, vì máy chấm so kết quả chính xác. Bài nhiều đáp án phải quy định thứ tự trong đề.

Chặng công bố được từng cái một, nên có thể ra mắt với 3–4 chặng đầu rồi bổ sung dần.

## 12. Các giai đoạn

| Giai đoạn | PR | Xong khi |
|---|---|---|
| 0. Kiểm kê đề | Không có PR | Có bảng bài đã có / còn thiếu theo chặng; bài sẵn có đã chạy thử lời giải |
| 1. Lộ trình | Backend + DB + docs, rồi giao diện | Sinh viên đi hết một chặng và mở được chặng sau |
| 2. Lửa và bài hôm nay | Backend + DB + docs, rồi giao diện | Làm bài hôm nay thì lửa tăng, bỏ lỡ thì trừ đóng băng |
| Song song: nội dung | File import | Từ 3 chặng đủ điều kiện công bố |

## 13. Kiểm thử

- **Qua chặng:** 4/6, 5/6; 3 vận dụng và 0 luyện tay; 12 luyện tay và 0 vận dụng; đã giải hết bài trước khi chặng mở; công bố chặng sau khi đã qua chặng cuối; gỡ và chèn chặng giữa; hai bài chấm xong cùng lúc.
- **Lửa:** quanh nửa đêm, chấm trễ, chuyển tháng, chuyển năm, 2 và 3 ngày lỡ, giải lại bài cũ, bản sao trên lớp của bài đã giải, chấm lại làm mốc giải lùi ngày.
- **Bài hôm nay:** từng nguồn 1–4, hai request đồng thời, bài bị xoá hoặc tắt giữa ngày, bài ôn nộp qua nửa đêm.
- **Quyền:** ma trận endpoint × vai trò; bài của lớp gọi qua `/practice` trả 404; chặng khoá; bài nộp của người khác; testcase ẩn không lộ.
- **Không ảnh hưởng lớp học:** bảng điểm, xuất Excel, lịch sử, dashboard không đổi; xoá cưỡng bức khoá học có bài đã giải vẫn thành công.
- **Lỗi giữa chừng:** ghi nhận tiến độ lỗi hoặc bị chờ khoá thì kết quả chấm vẫn lưu, và được bù ở lần mở sau.
- **Sửa testcase:** kết quả cũ, AI review và chấm lại sau khi thêm, sửa, thay cả bộ.
- **Tải:** JMeter nộp bài luyện tập và bài trên lớp cùng lúc; thời gian chờ của bài trên lớp không tăng đáng kể.
- Phần upsert, khoá và ràng buộc phải chạy cả trên PostgreSQL.

## 14. Kết quả review

Một người review độc lập đọc bản đầu và đối chiếu với code, nêu 20 mục. Các thay đổi chính:

| Lỗ hổng ở bản đầu | Cách xử lý |
|---|---|
| Sinh viên kẹt khi không còn bài mới để kích hoạt việc mở chặng | `recompute_stages` chạy cả khi mở trang (3.3) |
| Bài ôn lại có thể là bài của lớp, làm đổi điểm | Chỉ nhận bài ngân hàng (3.5) |
| Khoá ngoại mới làm hỏng xoá khoá học | Quy định rõ từng khoá ngoại (6) |
| Trùng khoá bị bỏ qua làm mất lửa | Gộp thay vì bỏ qua (6) |
| Bài ôn lặp mãi, ngày miễn chỉ ghi khi mở trang | Đổi nguồn 4, bỏ ngày miễn (5) |
| Luyện tập tranh hàng đợi với bài trên lớp | Tách nhóm worker và hạn mức chạy thử (7) |
| Sửa testcase làm lệch kết quả cũ, không cứu được người bị chấm sai | Lưu tổng lúc chấm, thêm chấm lại (8) |
| Tham lam và quy hoạch động gộp chung; thiếu merge sort, quick sort | Tách thành 11 chặng (3.1) |

**Không áp dụng:** `practice_enabled` mặc định tắt (Admin quên bật thì lại thiếu bài hôm nay); xử lý đề không có chữ ký (cột này đã bắt buộc từ migration `c6d7e8f9a0b1`).
