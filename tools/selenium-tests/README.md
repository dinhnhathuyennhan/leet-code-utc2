# Kiểm thử tự động giao diện ChamCode bằng Selenium

Bộ kiểm thử end-to-end gồm **54 test case**, viết bằng Python, pytest và Selenium 4. Mỗi test
mở trình duyệt thật (Chrome, Firefox hoặc Edge), thao tác trên trang web ChamCode như người
dùng và đối chiếu kết quả với backend. Sau mỗi lần chạy bộ test tự sinh hai báo cáo:

| File | Nội dung |
|---|---|
| `reports/TestReport_<ngày>_<giờ>.xlsx` | Báo cáo kiểm thử để nộp: sheet tổng hợp và mỗi màn hình một sheet test case (xem mục 4). Tên file là thời điểm chạy nên các lần chạy không ghi đè nhau |
| `reports/report.html` | Báo cáo chi tiết của pytest (mở bằng trình duyệt). Test lỗi kèm ảnh chụp màn hình và URL lúc lỗi |

---

## 1. Chạy nhanh (Windows)

Cần cài sẵn:

- [Python 3.11](https://www.python.org/downloads/). Khi cài, tick ô *Add python.exe to PATH*.
- Google Chrome. Không cần tải ChromeDriver: Selenium tự tải driver ở lần chạy đầu (máy cần có mạng).
- Một **tài khoản admin** trên hệ thống cần kiểm thử. Hỏi người quản lý dự án để lấy.

Các bước:

1. Mở thư mục `tools/selenium-tests` và nhấp đúp **`run-tests.bat`**. Lần đầu, script tự tạo file
   `.env` rồi dừng lại.
2. Mở file `tools\selenium-tests\.env` bằng Notepad và điền tài khoản admin:
   ```ini
   E2E_ADMIN_EMAIL=email-admin@st.utc2.edu.vn
   E2E_ADMIN_PASSWORD=mat-khau-admin
   ```
   Mặc định bộ test chạy trên bản deploy `https://utc2-chamcode.duckdns.org`. Muốn chạy trên
   máy mình thì xem mục 3.2.
3. Nhấp đúp `run-tests.bat` lần nữa. Lần đầu script tạo môi trường `.venv` và cài thư viện, mất
   khoảng 1 phút. Sau đó Chrome tự mở và chạy lần lượt các test. Toàn bộ 54 test mất khoảng
   12–15 phút trên bản deploy (lần chạy ngày 20/12/2026 với `--headless`: 12 phút 23 giây).
4. Khi chạy xong, cửa sổ in đường dẫn hai file báo cáo:
   ```
   ================= KET QUA =================
     Bao cao HTML : E:\...\tools\selenium-tests\reports\report.html
     Bao cao Excel: E:\...\tools\selenium-tests\reports\TestReport_2026-12-20_21-32-36.xlsx
     Tat ca test deu dat.
   ===========================================
   ```

> ⚠️ **Nhập đúng mật khẩu admin.** Một email đăng nhập sai 5 lần sẽ bị khoá đăng nhập 15 phút.
> Nếu lần chạy báo lỗi đăng nhập admin (`POST /auth/login -> 401`), sửa `.env` rồi mới chạy
> lại, đừng chạy liên tục.

## 2. Các cách chạy

Ba script dưới đây làm cùng một việc: tạo `.venv` nếu chưa có, cài `requirements.txt`, chạy
pytest rồi in đường dẫn báo cáo. Mọi tham số truyền vào script được chuyển nguyên cho pytest.

| Môi trường | Lệnh (chạy trong thư mục `tools/selenium-tests`) |
|---|---|
| cmd, hoặc nhấp đúp | `run-tests.bat` |
| PowerShell | `.\run-tests.ps1` (nếu bị chặn: `powershell -ExecutionPolicy Bypass -File .\run-tests.ps1`) |
| Git Bash, Linux, macOS | `./run-tests.sh` |

Ví dụ (thay `run-tests.bat` bằng script tương ứng):

```bat
run-tests.bat                              :: tất cả test, Chrome có giao diện
run-tests.bat --headless                   :: chạy ẩn trình duyệt, nhanh hơn
run-tests.bat -m smoke --headless          :: bộ nhanh 8 test
run-tests.bat -m "not judge"               :: bỏ 12 test cần máy chấm Judge0
run-tests.bat -m teacher                   :: một nhóm: auth, access, student, teacher, admin
run-tests.bat --browser=firefox            :: Firefox (hoặc --browser=edge)
run-tests.bat tests/test_admin.py          :: một file
run-tests.bat -k test_unlock_account       :: một test theo tên
```

Có thể chạy thẳng pytest (sau khi đã có `.venv`); kết quả và báo cáo giống hệt:

```bat
cd tools/selenium-tests
.venv\Scripts\activate          :: Git Bash: source .venv/Scripts/activate ; Linux/macOS: source .venv/bin/activate
set PYTHONUTF8=1                :: PowerShell: $env:PYTHONUTF8 = "1" ; bash: export PYTHONUTF8=1
pytest --headless
```

Test nào lỗi thì mở `reports/report.html` để xem ảnh chụp màn hình lúc lỗi.

## 3. Cấu hình

### 3.1. Biến trong `.env`

| Biến | Ý nghĩa | Giá trị trong `.env.example` |
|---|---|---|
| `UI_FRONTEND_URL` | Địa chỉ trang web | `https://utc2-chamcode.duckdns.org` |
| `E2E_API_URL` | Địa chỉ backend API | `https://utc2-chamcode-api.duckdns.org` |
| `E2E_ADMIN_EMAIL`, `E2E_ADMIN_PASSWORD` | Tài khoản admin có sẵn; mọi dữ liệu khác do test tự tạo | (bắt buộc điền) |
| `SELENIUM_TIMEOUT` | Số giây chờ tối đa cho một thao tác giao diện | 20 |
| `SELENIUM_JUDGE_TIMEOUT` | Số giây chờ tối đa cho một lần chấm bài | 150 |
| `SELENIUM_CLEANUP` | `1`: dọn dữ liệu test sau khi chạy; `0`: giữ lại để gỡ lỗi | 1 |

`.env` chứa mật khẩu thật nên đã có trong `.gitignore`, **không commit** file này. Biến đặt sẵn
trong môi trường (vd trên CI) được ưu tiên hơn `.env`.

### 3.2. Chạy trên máy local

1. Dựng hệ thống theo `README.md` ở root: Postgres và Judge0 bằng `docker compose`, backend
   (`uvicorn app.main:app`, cổng 8000), frontend (`npm run dev`, cổng 3000) và một tài khoản admin.
2. Tạo file `tools/selenium-tests/.env.local`:
   ```ini
   UI_FRONTEND_URL=http://localhost:3000
   E2E_API_URL=http://localhost:8000
   E2E_ADMIN_EMAIL=...
   E2E_ADMIN_PASSWORD=...
   ```
3. Chạy với `SELENIUM_ENV=local`, khi đó `.env.local` được đọc trước `.env`:
   ```
   set SELENIUM_ENV=local&& run-tests.bat --headless           (cmd)
   $env:SELENIUM_ENV = "local"; .\run-tests.ps1 --headless      (PowerShell)
   SELENIUM_ENV=local ./run-tests.sh --headless                 (bash)
   ```

Trên local, lần chạy đầu chậm hơn vì `npm run dev` biên dịch từng trang ở lần mở đầu tiên. Nếu
không có Judge0 thì thêm `-m "not judge"`.

## 4. Đọc báo cáo Excel

`reports/TestReport_<ngày>_<giờ>.xlsx` gồm:

- **Sheet `Test Report`** (tổng hợp): mỗi màn hình một dòng với số test case, kết quả trên trình
  duyệt đã chạy (Passed / Failed / Blocked / Not run), hình thức (Automation / Manual / N/A), loại
  (UI / Function / Validate) và Status Testing. Cột *Sheet name* là liên kết tới sheet chi tiết.
- **Sheet `SR_001` … `SR_005`** (mỗi màn hình một sheet): phần đầu đếm số test theo kết quả,
  hình thức và loại. Bên dưới mỗi test case một dòng: No. (ID), Main Category, Sub Category, Type,
  Pre-Conditions, Test Descriptions, Steps, Expected Result, Testing result, Execution và Remarks
  (tên test, thời gian chạy, lý do lỗi nếu có).

Quy đổi trạng thái: test đạt → **Passed**; lỗi → **Failed**; bị bỏ qua (vd thiếu tài khoản
admin) → **Blocked**; không nằm trong lần chạy này (vd chỉ chạy `-m smoke`) → **Not run**.

Muốn dựng lại file Excel từ kết quả lần chạy gần nhất (`reports/results.json`):
`python tools/build_test_case_report.py`.

## 5. Danh sách test case

⚖ = cần Judge0 chấm bài (marker `judge`). ★ = thuộc bộ nhanh (marker `smoke`).

**SR_001 – Đăng nhập, đổi mật khẩu, đăng xuất** (12 test, `tests/test_auth.py`)

| ID | Kịch bản | Loại |
|---|---|---|
| TC_AUTH_01 ★ | Đăng nhập thành công bằng tài khoản admin | Function |
| TC_AUTH_02 | Đăng nhập sai mật khẩu | Validate |
| TC_AUTH_03 | Bỏ trống email và mật khẩu | Validate |
| TC_AUTH_04 | Email không thuộc tên miền trường | Validate |
| TC_AUTH_05 ★ | Đăng nhập lần đầu bằng mật khẩu tạm bị buộc đổi mật khẩu | Function |
| TC_AUTH_06 | Xác nhận mật khẩu không khớp | Validate |
| TC_AUTH_07 | Mật khẩu mới quá yếu | Validate |
| TC_AUTH_08 | Nhập sai mật khẩu hiện tại | Validate |
| TC_AUTH_09 ★ | Đổi mật khẩu thành công rồi đăng nhập lại bằng mật khẩu mới | Function |
| TC_AUTH_10 | Đăng xuất rồi truy cập lại trang cần đăng nhập | Function |
| TC_AUTH_11 | Tài khoản bị khoá không đăng nhập được | Function |
| TC_AUTH_12 | Chặn đăng nhập sau nhiều lần sai mật khẩu | Function |

**SR_002 – Phân quyền truy cập** (4 test, `tests/test_access.py`)

| ID | Kịch bản | Loại |
|---|---|---|
| TC_ACC_01 ★ | Chưa đăng nhập không vào được trang dashboard | Function |
| TC_ACC_02 | Sinh viên không vào được trang admin và giảng viên | Function |
| TC_ACC_03 | Giảng viên không vào được trang admin và sinh viên | Function |
| TC_ACC_04 | Sinh viên không xem được bài nộp của sinh viên khác | Function |

**SR_003 – Sinh viên: lớp học, làm bài, nộp bài** (14 test, `tests/test_student.py`)

| ID | Kịch bản | Loại |
|---|---|---|
| TC_SV_01 ★ | Xem lớp học phần đã ghi danh và danh sách bài | UI |
| TC_SV_02 | Mở bài tập xem đề và mã khởi tạo | UI |
| TC_SV_03 ⚖ | Chạy thử code với testcase mẫu | Function |
| TC_SV_04 ⚖ | Nộp bài sai kết quả | Function |
| TC_SV_05 ⚖ | Nộp bài lỗi cú pháp | Function |
| TC_SV_06 ⚖★ | Nộp bài đúng đạt điểm tối đa (Python) | Function |
| TC_SV_07 ⚖ | Lịch sử nộp bài hiển thị đúng trạng thái | UI |
| TC_SV_08 ⚖ | Nộp bài bằng C++ đạt điểm tối đa | Function |
| TC_SV_09 ⚖ | Nộp bài bằng Java đạt điểm tối đa | Function |
| TC_SV_10 ⚖ | Nộp bài bằng JavaScript đạt điểm tối đa | Function |
| TC_SV_11 ⚖ | Nộp bài bằng C đạt điểm tối đa | Function |
| TC_SV_12 | Trang tổng quan hiện số lớp, tiến độ làm bài và lớp đã ghi danh | UI |
| TC_SV_13 | Trang Bài tập liệt kê bài của mọi lớp và tìm được theo tên bài | Function |
| TC_SV_14 | Không nộp được bài sau hạn nộp | Validate |

**SR_004 – Giảng viên: lớp học phần, bài tập, chấm điểm** (13 test, `tests/test_teacher.py`)

| ID | Kịch bản | Loại |
|---|---|---|
| TC_GV_01 ★ | Tạo lớp học phần | Function |
| TC_GV_02 | Tạo lớp học phần với ngày kết thúc trước ngày bắt đầu | Validate |
| TC_GV_03 | Thêm sinh viên vào lớp theo MSSV | Function |
| TC_GV_04 | Tạo buổi học | Function |
| TC_GV_05 | Tạo bài tập mới trong buổi học (chấm theo chữ ký hàm) | Function |
| TC_GV_06 ⚖ | Chấm điểm và gửi nhận xét cho bài nộp | Function |
| TC_GV_07 | Nhập điểm ngoài thang 0–10 | Validate |
| TC_GV_08 ⚖ | Xem và xuất bảng điểm Excel | Function |
| TC_GV_09 | Sửa tên, học kỳ và ngày kết thúc của lớp học phần | Function |
| TC_GV_10 | Xoá một sinh viên khỏi lớp học phần | Function |
| TC_GV_11 | Xoá buổi học chưa có bài tập | Function |
| TC_GV_12 | Xoá lớp học phần chưa có bài nộp | Function |
| TC_GV_13 ⚖ | Lọc bài nộp cần xử lý theo trạng thái | Function |

**SR_005 – Admin: tài khoản, lớp hành chính, ngân hàng đề** (11 test, `tests/test_admin.py`)

| ID | Kịch bản | Loại |
|---|---|---|
| TC_AD_01 ★ | Cấp tài khoản giảng viên | Function |
| TC_AD_02 | Cấp tài khoản sinh viên | Function |
| TC_AD_03 | Cấp tài khoản với email sai tên miền | Validate |
| TC_AD_04 | Đặt lại mật khẩu tài khoản | Function |
| TC_AD_05 | Khoá tài khoản thu hồi phiên đang đăng nhập | Function |
| TC_AD_06 | Nhập danh sách sinh viên từ file Excel | Function |
| TC_AD_07 | Tạo và xoá lớp hành chính | Function |
| TC_AD_08 | Lọc theo vai trò và tìm tài khoản | Function |
| TC_AD_09 | Mở khoá tài khoản đang bị khoá | Function |
| TC_AD_10 | Tìm đề nguồn theo mã bài và xem chi tiết | Function |
| TC_AD_11 | Xoá đề nguồn chưa gắn vào buổi học | Function |

Tiền điều kiện, các bước, dữ liệu và kết quả mong đợi của từng test nằm trong
`support/test_catalog.py` và được in ra file Excel.

## 6. Dữ liệu test và dọn dẹp

**Dữ liệu trông như dữ liệu thật** (`support/data.py`):

- Giảng viên và sinh viên mang họ tên Việt Nam ghép ngẫu nhiên, vd *Trần Minh Khôi*. Email giảng
  viên theo kiểu của trường (`khoitm@st.utc2.edu.vn`). Sinh viên có MSSV `6751071xxx`, email
  `<MSSV>@st.utc2.edu.vn` và thuộc lớp hành chính `CQ.67.CNTT`.
- Lớp học phần thuộc các môn lập trình cơ bản, vd `KTLT217` *Kỹ thuật lập trình - Nhóm 07*, học
  kỳ hiện tại. Buổi học có tên như *Buổi 1: Biến, kiểu dữ liệu và hàm*. Bài tập gồm *Tổng hai số
  nguyên*, *Kiểm tra số nguyên tố* và *Tổng các phần tử của mảng*.
- Trước khi tạo, bộ test đọc danh sách email, MSSV và mã lớp đang có trên hệ thống, rồi chỉ chọn
  giá trị **chưa ai dùng**. Nhờ vậy không bao giờ đụng vào dữ liệu thật.

**Dọn dẹp theo sổ ghi:** dữ liệu test không mang dấu hiệu riêng, nên mọi thứ bộ test sắp tạo đều
được ghi vào sổ `tools/selenium-tests/.test-data/ledger.jsonl` **trước khi tạo**. Chạy xong, bộ test chỉ
dọn những gì có trong sổ:

- lớp học phần (kèm buổi học, bài tập, bài nộp), đề nguồn và lớp hành chính do test tạo: **xoá**;
- tài khoản do test tạo: **khoá**. Backend không có chức năng xoá tài khoản, nên các tài khoản
  này vẫn hiện trong danh sách với trạng thái *Đã khoá*. Tài khoản admin không bao giờ bị khoá.

Cuối lần chạy, terminal in một dòng tổng kết, vd
`[selenium] Dọn dữ liệu test: xoá 15 mục (lớp học phần/đề/lớp hành chính), khoá 57 tài khoản`.

Nếu lần chạy bị ngắt giữa chừng (Ctrl+C, mất mạng) hoặc chạy với `SELENIUM_CLEANUP=0`, những gì
còn trong sổ được dọn ở lần chạy sau. Cũng có thể dọn thủ công:

```bat
.venv\Scripts\python.exe tools\cleanup_test_data.py          :: xem danh sách sẽ dọn
.venv\Scripts\python.exe tools\cleanup_test_data.py --yes    :: dọn thật
```

Sổ ghi nằm trên máy chạy test và được tách theo `E2E_API_URL`. Đừng xoá thư mục `.test-data/`
khi còn dữ liệu chưa dọn.

> **Giới hạn cần biết:** mỗi lần chạy đủ bộ tạo gần 60 tài khoản (giảng viên và sinh viên). Các
> tài khoản này bị khoá chứ không bị xoá, nên tài khoản sinh viên vẫn giữ MSSV của chúng. Dải `6751071000–6751071999` chỉ có
> 1000 mã, trừ đi số MSSV thật đã dùng. Khi hết, test báo
> `Hết MSSV trống trong dải 6751071000-999`; lúc đó cần đổi `STUDENT_CODE_PREFIX` trong `support/data.py`.

## 7. Cấu trúc thư mục

```
tools/selenium-tests/
  run-tests.bat / .ps1 / .sh   # chạy bằng một lệnh: cài đặt, chạy test, in đường dẫn báo cáo
  .env.example                 # mẫu cấu hình (copy thành .env)
  config.py                    # đọc .env / biến môi trường
  conftest.py                  # --browser/--headless, fixture trình duyệt, ảnh chụp lỗi, ghi kết quả, dọn dữ liệu
  pytest.ini                   # markers, đường dẫn báo cáo
  support/
    api_client.py              # tạo dữ liệu qua API (giảng viên, sinh viên, lớp, buổi, bài, nộp bài)
    data.py                    # sinh dữ liệu như thật: họ tên, MSSV, lớp học phần, đề bài, mã nguồn
    ledger.py, cleanup.py      # sổ ghi dữ liệu test và bước dọn dẹp
    excel_builder.py           # dựng file "Danh sách lớp học phần" cho test import
    test_catalog.py            # danh mục test case (nguồn của báo cáo Excel)
  pages/                       # Page Object Model: mỗi trang một class
    base_page.py               # chờ tường minh, click, nhập liệu, tìm theo chữ, toast
    auth_pages.py              # đăng nhập, đổi mật khẩu, đăng xuất
    student/ teacher/ admin/
  tests/                       # test_auth, test_access, test_student, test_teacher, test_admin
  tools/
    build_test_case_report.py  # sinh TestReport_<ngày>_<giờ>.xlsx từ reports/results.json
    cleanup_test_data.py       # dọn dữ liệu test còn sót
    github_summary.py          # bản tóm tắt kết quả cho GitHub Actions Job Summary
  reports/                     # (không commit) report.html, TestReport_*.xlsx, screenshots/, results.json
```

## 8. Viết thêm test

1. Khai báo test case trong `support/test_catalog.py`: ID mới (vd `TC_GV_14`), chức năng, loại
   `UI`/`Function`/`Validate`, tiền điều kiện, các bước, dữ liệu và kết quả mong đợi.
2. Thêm thao tác còn thiếu vào Page Object trong `pages/`. Test không chứa locator.
3. Viết test trong `tests/` với marker `tc`. Marker này bắt buộc: test thiếu nó, hoặc có ID không
   nằm trong catalog, làm pytest dừng ngay từ bước thu thập test.

```python
@pytest.mark.judge                 # nếu cần Judge0 chấm bài
@pytest.mark.tc("TC_GV_14")
def test_ten_kich_ban(driver, world_factory):
    world = world_factory(student_count=1, activate_students=True)
    login_as(driver, world.teacher.email, world.teacher.password, "teacher")
    page = TeacherCourseDetailPage(driver).open(TeacherCourseDetailPage.path_for(world.course_id))
    ...
```

Quy ước:

- Dữ liệu lấy từ `support/data.py`, không đặt tên kiểu "test123". Dữ liệu tạo qua **giao diện**
  phải được ghi sổ trước, vd `ledger.record("course", course.course_id, course.name)`. Dữ liệu tạo
  qua `api_client` đã được ghi sổ sẵn.
- Chỉ dùng chờ tường minh (`find`, `wait_text`, `wait_url`, `wait_toast`), không dùng `time.sleep`.
- Không dùng email admin cho kịch bản đăng nhập sai, vì email đó sẽ bị khoá đăng nhập 15 phút.

Fixture có sẵn: `driver`, `browser_factory` (mở thêm trình duyệt cho người dùng thứ hai),
`download_dir`, `admin_api`, `world_factory`, `new_student` (chưa đổi mật khẩu), `active_student`,
`active_teacher`.

Kiểm tra trước khi commit: `ruff check .` và `pytest --collect-only -q`.

## 9. CI

Workflow `.github/workflows/selenium.yaml` chạy tay (Actions → Selenium → Run workflow, có ô
nhập marker) hoặc tự chạy mỗi đêm, trên Chrome rồi Firefox ở chế độ headless. Địa chỉ hệ thống
lấy từ biến `APP_URL` và `NEXT_PUBLIC_API_URL` của repo (dùng chung với `cd.yaml`); đặt thêm
`E2E_FRONTEND_URL`, `E2E_API_URL` nếu muốn trỏ sang môi trường khác. Tài khoản admin **bắt buộc**
khai báo ở *Settings → Secrets and variables → Actions → Secrets*: `E2E_ADMIN_EMAIL` và
`E2E_ADMIN_PASSWORD`. Thiếu một trong các giá trị này thì workflow dừng ở bước *Kiểm tra cấu hình*.

Kết quả có ở hai nơi:

- **Job Summary** (trang tóm tắt của run, hiện ngay khi chạy xong): bảng tổng quan Passed / Failed /
  Blocked / Not run, bảng theo màn hình và danh sách test lỗi kèm lý do. Bước này do
  `tools/github_summary.py` sinh ra; chạy ở máy thì script in bản tóm tắt ra màn hình.
- **Artifact** `selenium-report-<browser>` (giữ 14 ngày): toàn bộ thư mục `reports/` gồm file Excel,
  `report.html` và ảnh chụp lỗi để xem chi tiết.

## 10. Lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| `Backend/Frontend không truy cập được` | Kiểm tra `UI_FRONTEND_URL`, `E2E_API_URL`, kết nối mạng và hệ thống có đang chạy không |
| `POST /auth/login -> 401` ngay đầu lần chạy | Sai `E2E_ADMIN_EMAIL` hoặc `E2E_ADMIN_PASSWORD` (email phân biệt hoa thường). Sửa `.env` trước khi chạy lại |
| `POST /auth/login -> 429` | Email bị khoá đăng nhập do sai nhiều lần; chờ 15 phút |
| Hầu hết test ở trạng thái Blocked | Thiếu tài khoản admin trong `.env` |
| Test ⚖ hết thời gian chờ | Judge0 không chạy hoặc chậm: tăng `SELENIUM_JUDGE_TIMEOUT`, hoặc chạy `-m "not judge"` |
| Không mở được trình duyệt, lỗi driver | Cài trình duyệt. Máy không có mạng thì Selenium Manager không tải được driver; khi đó cài driver thủ công và thêm vào `PATH` |
| `'python' is not recognized` khi chạy script | Cài Python 3.11, tick *Add python.exe to PATH*, rồi mở lại cửa sổ lệnh |
| PowerShell báo *running scripts is disabled* | Chạy `powershell -ExecutionPolicy Bypass -File .\run-tests.ps1` |
