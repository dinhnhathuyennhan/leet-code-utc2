# API AI review

AI review nhận xét code (độ phức tạp, lỗi tiềm ẩn, gợi ý tối ưu) bằng Ollama, mặc định là model `qwen2.5-coder:7b`.

- Code nằm ở `backend/app/api/ai_review.py` và `backend/app/modules/ai_review/`.
- Thiết kế giao diện: [ui-design-ai-review.md](ui-design-ai-review.md).

## Cấu hình

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Địa chỉ Ollama |
| `OLLAMA_MODEL` | `qwen2.5-coder:7b` | Model dùng để review |
| `OLLAMA_NUM_CTX` / `OLLAMA_NUM_PREDICT` | `12288` / `1536` | Cửa sổ ngữ cảnh / số token tối đa model sinh ra |
| `OLLAMA_MAX_CONCURRENCY` | `2` | Số lượt review chạy song song. Vượt quá thì trả `AI_BUSY` |
| `TS_PROXY_URL` | rỗng | Proxy Tailscale khi Ollama nằm trong tailnet (deploy). `entrypoint.sh` tự đặt khi có `TS_AUTHKEY` |
| `AI_REVIEW_MAX_PER_PROBLEM` | `3` | Số lượt review tối đa của một sinh viên cho một bài |

## Response chung: `AIReviewResponse`

| Field | Kiểu | Ghi chú |
|---|---|---|
| time_complexity | string | Ví dụ `O(n)` |
| space_complexity | string | |
| complexity_explanation | string | |
| issues | string[] | Các vấn đề trong code (có thể rỗng) |
| optimization | object | `is_optimizable`, `suggestion`, `expected_time_complexity`, `expected_space_complexity` |
| summary | string | Nhận xét tổng quát |

Model phải trả JSON đúng schema này. Nếu sai schema thì trả lỗi `AI_INVALID_RESPONSE`.

## Lỗi dùng chung

| Status | error_code | Khi nào |
|---|---|---|
| 503 | `AI_UNAVAILABLE` | Không gọi được Ollama (mất kết nối, proxy sai, model không tồn tại, 5xx) |
| 503 | `AI_BUSY` | Đã đủ `OLLAMA_MAX_CONCURRENCY` lượt đang chạy |
| 504 | `AI_TIMEOUT` | Ollama không trả kết quả kịp |
| 502 | `AI_INVALID_RESPONSE` | Ollama trả dữ liệu sai schema |
| 422 | `CODE_TOO_LONG` | Code dài hơn 15 000 ký tự (mức AI đọc trọn được trong một lượt) |

## POST /ai/review/{submission_id}: sinh viên review bài nộp

**Request body** (tuỳ chọn): `{"locale": "vi" | "en"}`. Không gửi body thì dùng `"vi"`.

Code, ngôn ngữ và đề bài luôn được lấy từ database theo `submission_id`. Client không đổi được nội dung đem đi review.

**Response 200 OK**: `AIReviewResponse`. Nội dung viết bằng ngôn ngữ của `locale`.

**Response lỗi** (ngoài các lỗi dùng chung)

| Status | error_code | Khi nào |
|---|---|---|
| 404 | `NOT_FOUND` | Bài nộp không tồn tại hoặc không phải của người gọi |
| 403 | `FORBIDDEN` | Bài nộp thuộc bài kiểm tra (`exam_attempt_id` khác null): không dùng được AI review, kể cả `GET .../usage` |
| 409 | `SUBMISSION_NOT_ACCEPTED` | Bài nộp chưa pass toàn bộ testcase, so với số testcase **lúc chấm** (`submission.total_testcases`; rỗng thì dùng số testcase hiện tại của đề) |
| 429 | `AI_REVIEW_LIMIT_REACHED` | Đã dùng hết `AI_REVIEW_MAX_PER_PROBLEM` lượt cho bài này |
| 409 | `PROBLEM_IN_EXAM` | Sinh viên đang thi một đề có bản sao của bài này; nộp bài thi xong thì dùng lại được (kể cả `GET .../usage`) |

**Quy tắc nghiệp vụ**

- Lượt được giữ **trước** khi gọi Ollama (bảng `ai_review_usage`, unique theo sinh viên, bài và số thứ tự lượt), nên bấm liên tục cũng không vượt giới hạn.
- Nếu AI lỗi (timeout, mất kết nối, sai schema...) thì lượt vừa giữ được hoàn lại.
- Giới hạn tính theo **bài tập**, không theo bài nộp. Nộp lại bài mới không làm tăng số lượt.
- Dùng được cho cả bài nộp luyện tập ([api-design-practice.md](api-design-practice.md)). Bài ngân hàng và bản sao trên lớp là hai bài khác nhau nên lượt tính riêng.
- **Yêu cầu quyền**: Student, và phải là chủ bài nộp.

## GET /ai/review/{submission_id}/usage: số lượt còn lại

**Response 200 OK**: `{"limit": 3, "used": 1, "remaining": 2}`. Đây là số lượt của bài tập chứa bài nộp này.

**Response lỗi**: 404 khi bài nộp không tồn tại hoặc không phải của người gọi.

- **Yêu cầu quyền**: Student, và phải là chủ bài nộp.

## POST /ai/review: review code tuỳ ý

**Request body**

| Field | Kiểu | Bắt buộc | Ghi chú |
|---|---|---|---|
| code | string | có | 1–15 000 ký tự |
| language | string | không | Mặc định `python`. Chỉ cho chữ, số và `+ # . _ -`, khoảng trắng, để không chèn được chỉ thị vào prompt |

**Response 200 OK**: `AIReviewResponse`, luôn bằng tiếng Việt.

- Prompt dùng giọng trung tính: không nói code "đã pass hết testcase", vì code này chưa được chấm.
- **Yêu cầu quyền**: Admin hoặc Teacher. Sinh viên không được gọi, vì endpoint này bỏ qua cả điều kiện pass hết testcase lẫn giới hạn lượt.

## POST /ai/problems/{problem_id}/review-preview: review khi chạy thử

Dùng khi Admin/Teacher soạn đề và muốn xem AI nhận xét lời giải mẫu vừa chạy thử.

**Request body**: giống `AIReviewRequest` (`code`, `language`, `problem_title`, `problem_description`, `constraints`, `locale`), cộng thêm `preview_token`.

- `preview_token` là `review_token` do endpoint chạy thử (`POST /courses/{course_id}/lessons/{lesson_id}/problems/{problem_id}/run`) trả về.
- Token có hạn 10 phút và gắn với người chạy, bài, ngôn ngữ và mã băm của code.
- Kết quả chấm trong token được đưa vào prompt.

**Response lỗi**

- 409 `CONFLICT` khi token sai, hết hạn, không khớp người, bài, ngôn ngữ hay code, hoặc lần chạy thử bị `internal_error`.
- Lỗi gọi Ollama trả 504 hoặc 502 dạng `{"detail": "..."}` (`HTTPException`), không theo format `error_code`.

- **Yêu cầu quyền**: Admin hoặc Teacher.

## GET /ai/test-connection: kiểm tra kết nối Ollama

**Response 200 OK**: `{"connected": true, "model": "qwen2.5-coder:7b", "model_available": true}`.

**Response lỗi**: 504 khi Ollama không phản hồi kịp, 502 khi không kiểm tra được.

- **Yêu cầu quyền**: Admin.
