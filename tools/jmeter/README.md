# JMeter load plans

Bộ kiểm tải cho các API hiện có có nguy cơ nghẽn khi nhiều người cùng truy cập. Các plan là HTTP API test, không mô phỏng browser/UI.

## Các plan

| File | Luồng/API chính | Tài khoản |
|---|---|---|
| `auth-login.jmx` | `POST /auth/login`; đo chi phí xác thực, hash mật khẩu và phát access token | Student test account |
| `student-read-path.jmx` | `GET /`, `/courses`, lesson detail, problem detail và `/submissions/mine` | Student đã enroll course có lesson/problem mẫu |
| `teacher-queue-read.jmx` | `GET /courses` và `GET /submissions/pending` (truy vấn hàng đợi, thống kê bài nộp) | Teacher sở hữu course có submission |
| `code-run.jmx` | `POST .../problems/{problem_id}/run`; đồng bộ gọi Judge0 | Student đã enroll và có quyền xem bài |
| `submit-and-poll.jmx` | `POST .../submissions` rồi poll `GET /submissions/{id}/result` đến trạng thái cuối hoặc hết giới hạn | Student đã enroll và có quyền nộp bài |

`POST /run` và `POST /submissions` gây tải lên Judge0; submit còn tạo dữ liệu bài nộp. Chạy hai plan này riêng, bắt đầu ít virtual users, dùng tài khoản/dữ liệu test. Plan dùng bài Python mẫu theo chữ ký `twoSum(nums, target)`; hãy thay đoạn code trong JMX nếu bài kiểm thử có chữ ký khác. Kết quả judge sai vẫn tạo tải thực, nhưng cần chọn đề chạy nhanh và có testcase ổn định.

## Endpoint và dữ liệu cần chuẩn bị

- Backend API chạy ở target bạn cho phép kiểm thử. Mặc định plan trỏ `http://localhost:8000`.
- Một tài khoản student test có quyền truy cập course, lesson, problem cấu hình bên dưới; một tài khoản teacher test sở hữu course có submission.
- Điền `tools/jmeter/user.properties` từ `user.properties.example`. File này đã được ignore khỏi Git; không đưa credential vào JMX, command line, report hoặc commit.
- Cần điền `course_id`, `lesson_id`, `problem_id` đúng với dữ liệu môi trường test. `submit-and-poll.jmx` cần bật nộp bài trên lesson/problem và sẽ sinh submission mới mỗi vòng lặp.
- Bắt đầu bằng bài có ít testcase và code kết thúc nhanh. Khi đo judge, theo dõi đồng thời backend, PostgreSQL, Judge0 (CPU/RAM/concurrency/queue), latency và error rate.

Các API thi chưa có trong router hiện tại nên chưa có plan dành riêng cho kỳ thi; khi endpoint thi được triển khai, bổ sung plan cho lấy đề, autosave/submit bài thi và truy vấn trạng thái theo đúng contract mới.

## Chạy

Cài Apache JMeter 5.6+ trên máy tạo tải. Tạo file cấu hình local, điền host/port/credentials/ID trước khi chạy:

```powershell
Copy-Item tools/jmeter/user.properties.example tools/jmeter/user.properties
```

Ví dụ chạy baseline một plan trên máy test, 1 thread, 1 vòng. Thư mục output phải tồn tại và HTML output chưa được tạo:

```powershell
New-Item -ItemType Directory -Force tools/jmeter/results | Out-Null
jmeter -n -t tools/jmeter/student-read-path.jmx -q tools/jmeter/user.properties `
  -Jthreads=1 -Jramp=1 -Jloops=1 `
  -l tools/jmeter/results/student-read-smoke.jtl `
  -e -o tools/jmeter/results/student-read-smoke-html
```

Các tham số `threads`, `ramp`, `loops` có thể truyền cho mọi plan:

| Loại lượt chạy | Gợi ý ban đầu | Mục tiêu |
|---|---|---|
| Smoke | `threads=1 ramp=1 loops=1` | Xác nhận URL, auth, fixture và assertion đúng |
| Baseline | `threads=5 ramp=30 loops=10` | Lấy latency/error nền ở tải thấp |
| Load | `threads=10 ramp=60 loops=20` rồi tăng theo nấc | Xác định mức tải dự kiến với lỗi/latency chấp nhận được |
| Stress | Tăng threads từng nấc vượt mức load đã đạt | Tìm điểm bão hòa; dừng khi lỗi tăng, latency vượt ngưỡng hoặc tài nguyên chạm trần |
| Spike | Tăng nhanh ramp, ví dụ `threads=10 ramp=2 loops=10` | Quan sát phục hồi khi có đợt truy cập dồn |

Đây là điểm xuất phát, không phải capacity mục tiêu hay cam kết cho production. Hiệu chỉnh theo số người dùng đồng thời dự kiến, SLO và giới hạn của target. Giữ JMeter chạy trên máy riêng; không dùng GUI để tạo tải lớn. Với các plan code-run/submit, giảm thread đáng kể so với read-only vì một request có thể chiếm worker/API, database connection và Judge0.

## An toàn khi chạy

- Mặc định chỉ `localhost`, 1 thread và 1 vòng; không nhắm vào production do vô tình.
- Không chạy stress/spike lên production. Với hạ tầng hiện tại, tải code có thể bão hòa Judge0/EC2 và ảnh hưởng người dùng; cần môi trường hoặc bản sao dữ liệu/hạ tầng cô lập để đo tải cao. Nếu chỉ có production, giới hạn ở smoke hoặc baseline rất nhỏ trong cửa sổ bảo trì có giám sát và tiêu chí dừng rõ ràng.
- Không dùng tài khoản thật. Login load test nhiều lần có thể gây tải bcrypt và kích hoạt kiểm soát đăng nhập; dùng tài khoản test với mật khẩu hợp lệ.
- Theo dõi cloud billing: stress test làm tăng CPU/network/database và có thể phát sinh chi phí.
- JTL/HTML báo cáo có thể chứa dữ liệu response; giữ nội bộ và kiểm tra trước khi chia sẻ.

## Tạo lại JMX

Nếu chỉnh plan bằng generator:

```powershell
python tools/jmeter/generate_plans.py
```
