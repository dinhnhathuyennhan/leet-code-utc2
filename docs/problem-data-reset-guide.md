# Làm lại dữ liệu đề sau khi chuyển sang chấm theo chữ ký hàm

Tài liệu này dùng cho Task 6 trong [proposals/unified-function-signature.md](proposals/unified-function-signature.md) (mục 6). Sau khi deploy bản chấm theo chữ ký hàm, các đề cũ có `signature` NULL và sinh viên không chạy hay nộp được. Theo quyết định của nhóm, ta không viết migration chuyển dữ liệu. Thay vào đó:

1. đổi file JSON đề của nhóm sang format mới;
2. xoá đề cũ khỏi DB;
3. import lại file mới.

Hai script hỗ trợ nằm trong `backend/tools/`:

| Script | Việc làm | Đụng DB? |
|---|---|---|
| `convert_problem_json.py` | Đổi file JSON đề cũ sang format có `signature`, kèm file báo cáo | Không, chỉ đọc và ghi file |
| `clear_problems.py` | Xoá đề cũ cùng testcase, bài nộp, lượt AI review và dữ liệu luyện tập của chúng | Có. **Mặc định chỉ chạy thử**, phải có `--yes` mới xoá |

## 1. Ảnh hưởng

- **Mất**: mọi đề cũ (cả trong ngân hàng lẫn bản sao trong buổi học), testcase, **bài nộp và điểm** của các đề đó, và lượt AI review. Nếu DB đã có khu luyện tập (migration `d7e8f9a0b1c2`) thì mất thêm: các đề đó trong những chặng của lộ trình, và ghi nhận sinh viên đã giải chúng. Từ migration `e8f9a0b1c2d3` còn mất bài hôm nay trỏ tới các đề đó (sinh viên được giao bài khác). Bản backup ở bước 3.1 giữ lại để tra cứu khi cần.
- **Giữ nguyên**: tài khoản, lớp hành chính, lớp học phần, ghi danh, buổi học, tag, các chặng của lộ trình (tiêu đề, bài đọc, trạng thái), việc sinh viên đã mở, đã qua chặng, và ngày có lửa (`streak_day`): dọn đề không làm sinh viên mất lửa.
- **Chặng đang công bố có thể thiếu hoặc hết bài**, vì script không kiểm tra điều kiện công bố. Trước khi xoá, Admin nên gỡ các chặng bị ảnh hưởng về nháp. Sau khi import, chọn lại bài cho từng chặng rồi công bố lại.
- Sau khi import, đề mới chỉ nằm trong **ngân hàng đề**. Giảng viên phải gắn lại đề vào từng buổi học (Soạn buổi → "Thêm từ ngân hàng"). `total_number_assignment` của buổi học được script đếm lại, nên buổi học sẽ về 0 bài cho tới khi gắn lại.

Nếu prod đang có lớp học thật với điểm của sinh viên, **cả nhóm phải xác nhận trước** khi làm trên prod.

## 2. Đổi file JSON (làm trên máy, không cần DB)

Chạy trong `backend/`, dùng venv của backend:

```powershell
cd backend
python -m tools.convert_problem_json D:\du-lieu\de-cu.json -o D:\du-lieu\de-moi.json
```

- File vào nhận cả ba dạng như khi import: một đề, một mảng đề, hoặc `{ "problems": [...] }`.
- Script ghi ra `de-moi.json` (chỉ gồm các đề chuyển được) và `de-moi.report.md` (đổi chỗ bằng `--report`).
- Mã thoát: `0` khi mọi đề chuyển được, `1` khi có đề bị bỏ qua, `2` khi file vào không đọc được.

### 2.1. Cách suy chữ ký

| Nguồn | Kết quả |
|---|---|
| `function_name` cũ | `signature.function_name` |
| Type hint của hàm trong starter Python (hàm thường hoặc method của `class Solution`; `self` bị bỏ) | Tên và kiểu tham số, kiểu trả về |
| `int` | `int`, hoặc `long` nếu testcase có giá trị vượt 32-bit |
| `float`, `str`, `bool` | `double`, `string`, `bool` |
| `List[X]` / `list[X]` | `X[]` (tối đa 2 chiều) |
| `Dict`, `Tuple`, `Any`, `Union`, `Optional`, `X \| None`, lớp tự định nghĩa | `any`: đề chỉ còn Python/JavaScript |
| Không có type hint | Suy từ giá trị testcase. Số nguyên lẫn số thực ⇒ `double`; giá trị lẫn lộn, `null`, object ⇒ `any`; chỉ thấy mảng rỗng ⇒ `any[]` |
| Không có starter Python | Tên tham số là `arg1`, `arg2`... và kiểu suy từ testcase (có ghi trong báo cáo) |

Sau khi suy, mỗi đề được validate lại bằng **đúng schema import của backend**. Đề nào không qua thì không được ghi vào file mới.

`tags` của đề mới để rỗng. Có thể gắn tag (slug trong `GET /tags`, tối đa 5) vào file trước khi import, hoặc gắn sau trên giao diện.

### 2.2. Đề trong báo cáo "Không chuyển được"

| Lý do | Cách xử lý |
|---|---|
| Đề stdin/stdout (không có `function_name`) | Viết lại thành dạng hàm, hoặc bỏ |
| Hàm không trả về (`-> None`) có tham số | Format mới so **tham số đầu tiên sau khi gọi** (giống LeetCode), còn `expected_output` cũ là `null`. Sửa `expected_output` thành giá trị mảng sau khi sửa tại chỗ và đặt `return_type: "void"`, hoặc đổi đề sang trả về giá trị |
| Số đối số khác nhau giữa các testcase, hoặc số tham số trong starter Python khác số đối số | Sửa testcase hoặc starter |
| Không qua validate của backend (ví dụ type hint `int` nhưng testcase truyền `"5"`, tên tham số kết thúc bằng `Size`) | Sửa theo thông báo lỗi; lỗi có ghi testcase và tham số |

Đề có `any` vẫn được chuyển nhưng chỉ chạy được Python/JavaScript. Báo cáo liệt kê các đề này để nhóm cân nhắc đổi sang kiểu cụ thể cho đủ 5 ngôn ngữ.

Sửa xong thì có thể sửa trực tiếp vào file mới theo format ở [api-design-problem.md](api-design-problem.md), hoặc sửa file cũ rồi chạy lại script. Cuối cùng, kiểm tra trước bằng **Ngân hàng đề → Import JSON** (bước xem trước không ghi DB) trên môi trường đã deploy bản mới.

## 3. Dev (máy local)

### 3.1. Backup

Làm theo mục 2 của [db-schema-upgrade-local-guide.md](db-schema-upgrade-local-guide.md) (`pg_dump -Fc` từ container `cham-code-db`, rồi kiểm tra bằng `pg_restore -l`).

### 3.2. Lên code mới và migrate

```powershell
docker compose run --rm migrate
```

Hoặc trong `backend/`: `$env:DB_SERVER="127.0.0.1"; alembic upgrade head`. Migration `b5c6d7e8f9a0` thêm cột `signature` và hai bảng `tag`, `problem_tag`. Đề cũ có `signature` NULL.

### 3.3. Xoá đề cũ

```powershell
cd backend
$env:DB_SERVER="127.0.0.1"
python -m tools.clear_problems          # chạy thử: in số đề, testcase, bài nộp, lượt AI review, bài trong chặng, lượt đã giải, bài hôm nay sẽ xoá
python -m tools.clear_problems --yes    # xoá thật
```

- Mặc định script chỉ xoá đề **chưa có chữ ký**. Thêm `--all` để xoá mọi đề (kể cả đề đã import theo format mới). Sau migration `c6d7e8f9a0b1`, mọi đề đều có chữ ký nên chỉ `--all` mới xoá được gì.
- Mọi thứ chạy trong một transaction: lỗi giữa chừng thì không có gì bị xoá.

### 3.4. Import và kiểm tra

1. Admin: **Ngân hàng đề → Import JSON** → chọn `de-moi.json` → xem trước → Import.
2. `python -m tools.live_judge_check` (cần backend và Judge0) để kiểm tra driver 5 ngôn ngữ.
3. Gắn vài đề vào một buổi học thử, đăng nhập sinh viên, rồi **Kiểm tra đáp án** và **Nộp bài** bằng cả 5 ngôn ngữ (đề có `any` thì chỉ Python/JS).
4. Chạy lại `python -m tools.clear_problems`: phải ra 0 đề.

## 4. Prod (EC2)

**Chỉ làm khi nhóm đã xác nhận.** Các lệnh chạy trên server `chamcode-app`, trong `/opt/chamcode`.

1. **Deploy** release có chữ ký hàm theo [deploy-ec2-cd.md](deploy-ec2-cd.md). `deploy.sh` tự backup DB (`~/backups/before-<version>-*.dump`) và backend chạy `alembic upgrade head` khi khởi động.
2. **Backup thêm một bản** ngay trước khi xoá (dữ liệu có thể đã đổi sau lúc deploy):
   ```bash
   cd /opt/chamcode
   bash deploy.sh db pg_dump -Fc -d ChamCodeDB > ~/backups/before-clear-problems-$(date +%Y%m%d-%H%M%S).dump
   ls -l ~/backups | tail -3        # file phải khác rỗng
   ```
3. **Chạy thử, rồi xoá** (image backend đã có sẵn `tools/`):
   ```bash
   docker compose exec backend python -m tools.clear_problems
   docker compose exec backend python -m tools.clear_problems --yes
   ```
4. **Import** `de-moi.json` bằng tài khoản Admin trên giao diện, rồi kiểm tra như mục 3.4 (bước 3 và 4).
5. Báo giảng viên gắn lại đề vào buổi học. Nếu đang dùng khu luyện tập: Admin xem chặng nào thiếu bài (`GET /admin/roadmap/health`), rồi chọn lại bài và công bố lại.

**Quay lại trạng thái trước khi xoá**: restore bản backup ở bước 2 theo đoạn "Rollback bằng tay" trong [deploy-ec2-cd.md](deploy-ec2-cd.md):

```bash
docker compose stop backend
bash deploy.sh db pg_restore -d ChamCodeDB --clean --if-exists --no-owner --no-privileges < <file backup>
docker compose start backend
```

## 5. Sau khi dev và prod đều xong

Task 7 (dọn code cũ) có migration `c6d7e8f9a0b1` chuyển `problem.signature` thành `NOT NULL` và xoá các cột cũ. Migration đó **chỉ chạy được khi không còn đề nào thiếu chữ ký**. Nếu còn, migration dừng và báo lỗi, và `deploy.sh` sẽ tự rollback. Vì vậy chỉ đưa Task 7 lên một release **sau** khi đã làm xong tài liệu này trên cả dev và prod.
