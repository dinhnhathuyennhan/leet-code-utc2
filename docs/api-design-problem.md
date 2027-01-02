# Thiết kế API — Quản lý bài tập (Problem)

## Quy ước

- `lesson_id = null` **và** `exam_id = null` biểu thị Problem nằm trong bank; Problem khác gắn trực tiếp vào Lesson (`lesson_id`) hoặc vào bài kiểm tra (`exam_id`).
- Problem của bài kiểm tra (`exam_id` khác null) không phải bài bank: không xuất hiện trong `GET /problems` với mọi vai trò (chỉ xem qua trang bài kiểm tra), `GET/PATCH/DELETE /problems/{problem_id}` trả 404 và API testcase của bank cũng trả 404. Teacher chủ Course vẫn sao chép được bài của bài kiểm tra sang Lesson hoặc bài kiểm tra khác. Bài của bài kiểm tra được tạo/gỡ qua API exam (`api-design-exam.md`) và không sửa được.
- Problem trong bank là nguồn dùng chung, chưa thuộc Course nào. Khi thêm vào Lesson, hệ thống tạo một Problem mới cho Lesson; không đổi `lesson_id` của bản nguồn.
- Chưa có `created_by` cho Problem, archive hoặc Assignment snapshot.
- Problem gắn Lesson (bản sao trong buổi học) chỉ được quản lý bởi Teacher chủ Course: tạo trong Lesson, sửa, xoá, upload testcase. Admin chỉ xem (403 khi gọi API ghi). Endpoint testcase của bank (`/problems/{problem_id}/testcases`, chỉ Admin) chỉ nhận bài bank (`lesson_id` và `exam_id` đều null), bản sao trong Lesson hoặc bài kiểm tra trả 404.
- **Ngân hàng bài chỉ Admin được ghi**: tạo (`POST /problems`), import (`POST /problems/import`, `/import/preview`), sửa (`PATCH /problems/{problem_id}`) và xoá (`DELETE /problems/{problem_id}`) bài bank đều yêu cầu Admin. Teacher chỉ xem/tìm bài bank (`GET /problems`, `GET /problems/{problem_id}`), sao chép bài vào Lesson (`POST /courses/{course_id}/lessons/{lesson_id}/problems`) hoặc tạo bài mới thẳng trong Lesson (`POST /courses/{course_id}/lessons/{lesson_id}/problems/new`).
- Bài bank bật `practice_enabled` (mặc định bật) có thể đưa vào lộ trình luyện tập cho sinh viên tự làm, xem [api-design-practice.md](api-design-practice.md). Vì vậy bài bank cũng có Submission.
- **Liên kết bản sao với bài nguồn**: bản sao trong Lesson hoặc bài kiểm tra lưu `source_problem_id` trỏ tới bài bank (chép từ một bản sao khác thì lấy bài bank của bản đó). Sinh viên giải bản sao thì khu luyện tập tính là đã giải bài bank. Field này không có trong response. Liên kết bị cắt khi:
  - Teacher đổi chữ ký hoặc nội dung testcase của bản sao (chỉ đổi testcase mẫu/ẩn thì giữ);
  - Admin đổi chữ ký của bài bank: mọi bản sao bị cắt, và những lần giải ở bản sao không còn tính cho bài bank;
  - bài bank bị xoá.
- Datetime request phải kèm UTC offset; response dùng giờ Việt Nam với offset `+07:00`. `start_datetime` mở đề; `end_datetime` chỉ chặn Submit và không chặn xem đề.
- Với Problem đã gắn Lesson, lịch được suy ra từ `Lesson.start_date`/`end_date`; không chỉnh lịch riêng trên Problem. Khi ngày Lesson thay đổi, các Problem thuộc Lesson được đồng bộ về đầu ngày bắt đầu và cuối ngày kết thúc theo giờ Việt Nam.
- **Chỉ có một cách chấm, giống LeetCode**: mỗi Problem có một **chữ ký hàm** (`signature`) không phụ thuộc ngôn ngữ. Từ chữ ký, hệ thống tự sinh starter code và driver chấm cho từng ngôn ngữ. Sinh viên chỉ viết phần thân hàm; driver đọc đối số JSON, gọi hàm và so giá trị trả về với `expected_output`. Không còn chế độ stdin/stdout.
- Ngôn ngữ hệ thống: `python`, `javascript`, `c`, `cpp`, `java`. Ngôn ngữ **của một Problem** được suy ra từ các kiểu trong chữ ký (mục "Hệ kiểu"); đa số đề có đủ 5.
- **Lưu ý khi soạn testcase** (rút ra từ review production `1.0.0-rc.1`):
  - Đầu vào kiểu `any` là dict có **khoá dạng số** (vd `{"FIRST_NAME": ..., "1": 35}`): JavaScript luôn đưa khoá số lên đầu object, nên lời giải phụ thuộc thứ tự khoá cho kết quả khác Python (đã gặp ở HumanEval/95, test #36). Tránh testcase phụ thuộc thứ tự khoá.
  - Bộ testcase phải phân biệt được lời giải sai. Cảnh báo "N testcase có cùng expected_output" của `POST .../testcases/preview` là dấu hiệu bộ test yếu (HumanEval/163 có 37/50 test cùng kết quả `[]`, lời giải sai vẫn qua 20/50).

## Chữ ký hàm (`signature`)

```json
{
  "function_name": "twoSum",
  "params": [
    { "name": "nums",   "type": "int[]" },
    { "name": "target", "type": "int" }
  ],
  "return_type": "int[]"
}
```

| Field | Kiểu | Ràng buộc |
|---|---|---|
| function_name | string | Identifier ASCII (`[A-Za-z_][A-Za-z0-9_]*`), tối đa 100 ký tự; không là từ khoá của Python, JavaScript, C, C++, Java; không là `main`, `Solution`, `Main`; không bắt đầu bằng `__cham` |
| params | array | 0–10 phần tử. Mỗi phần tử `{ "name", "type" }`. `name` theo cùng luật identifier, tối đa 50 ký tự, không trùng nhau, không trùng `function_name`, không kết thúc bằng `Size`/`ColSize`, không là `returnSize`/`returnColumnSizes` (C dùng các tên này) |
| return_type | string | Một kiểu trong hệ kiểu, hoặc `void` |

### Hệ kiểu

| Kiểu | Giá trị JSON hợp lệ | Python | JavaScript (JSDoc) | C++ | Java | C (tham số) |
|---|---|---|---|---|---|---|
| `int` | số nguyên trong [-2^31, 2^31-1] | `int` | `number` | `int` | `int` | `int x` |
| `long` | số nguyên, \|x\| ≤ 2^53 | `int` | `number` | `long long` | `long` | `long long x` |
| `double` | số (nguyên hoặc thực) | `float` | `number` | `double` | `double` | `double x` |
| `bool` | `true` / `false` | `bool` | `boolean` | `bool` | `boolean` | `bool x` |
| `char` | chuỗi đúng 1 ký tự ASCII | `str` | `character` | `char` | `char` | `char x` |
| `string` | chuỗi | `str` | `string` | `string` | `String` | `char* x` |
| `T[]` | mảng phần tử kiểu `T` | `List[T]` | `T[]` | `vector<T>` | `T[]` | `T* x, int xSize` |
| `T[][]` | mảng các mảng kiểu `T` (các hàng có thể dài khác nhau) | `List[List[T]]` | `T[][]` | `vector<vector<T>>` | `T[][]` | `T** x, int xSize, int* xColSize` |
| `any` | JSON bất kỳ | `Any` | `*` | — | — | — |
| `void` (chỉ cho `return_type`) | xem quy tắc hàm `void` bên dưới | `None` | `void` | `void` | `void` | `void` |

- `T` là một trong `int`, `long`, `double`, `bool`, `char`, `string`, `any`. Không có mảng 3 chiều.
- **Hàm `void`** (giống LeetCode, ví dụ *Reverse String*, *Rotate Array*): hàm sửa tại chỗ tham số đầu tiên, kết quả được so là **giá trị tham số đầu tiên sau khi gọi**, nên `expected_output` phải đúng kiểu tham số đầu tiên. Hàm `void` không có tham số thì kết quả là `null`. Starter Python/JS của hàm `void` có tham số kèm ghi chú `Do not return anything, modify <tham số đầu> in-place instead.` như LeetCode.
- Kiểu trả về trong C theo quy ước LeetCode: `T[]` ⇒ `T* f(..., int* returnSize)`; `T[][]` ⇒ `T** f(..., int* returnSize, int** returnColumnSizes)`; `string` ⇒ `char*`.
- **Ngôn ngữ hỗ trợ**: mọi kiểu hỗ trợ đủ 5 ngôn ngữ, riêng `any` (kể cả `any[]`, `any[][]`) chỉ có Python và JavaScript. `supported_languages` của Problem = giao các tập trên mọi tham số và kiểu trả về, rồi giao với ngôn ngữ đang bật trong cấu hình server (`JUDGE_LANGUAGES`).

### Starter code sinh ra

Giống LeetCode. Ví dụ với chữ ký `twoSum` ở trên:

```python
class Solution:
    def twoSum(self, nums: List[int], target: int) -> List[int]:
        
```
```javascript
/**
 * @param {number[]} nums
 * @param {number} target
 * @return {number[]}
 */
var twoSum = function(nums, target) {
    
};
```
```cpp
class Solution {
public:
    vector<int> twoSum(vector<int>& nums, int target) {
        
    }
};
```
```java
class Solution {
    public int[] twoSum(int[] nums, int target) {
        
    }
}
```
```c
/**
 * Note: The returned array must be malloced, assume caller calls free().
 */
int* twoSum(int* nums, int numsSize, int target, int* returnSize) {
    
}
```

Starter code không có dòng import/include: driver thêm sẵn `from typing import *` (Python), `<bits/stdc++.h>` + `using namespace std` (C++), `java.util.*` (Java), `stdio.h`, `stdlib.h`, `string.h`, `stdbool.h`, `math.h` (C). Starter code **không sửa tay được**.

### Chấm bài

- Driver gọi hàm của sinh viên (Python: method của `Solution`, hoặc hàm tự do cùng tên; JavaScript: hàm cùng tên; C++/Java: method của `Solution`; C: hàm tự do), rồi in kết quả JSON sau một **dấu mốc ngẫu nhiên** sinh riêng cho mỗi lần chấm (Run, preview, mỗi bài nộp). Output mà sinh viên tự in (`print`, `console.log`, `printf`, `cout`, `System.out`) trong lúc hàm chạy không ảnh hưởng kết quả.
- Java: Judge0 biên dịch file `Main.java`, nên lớp của sinh viên phải là `class Solution` (driver tự bỏ `public` nếu sinh viên viết `public class Solution`) và không được đặt lớp nào tên `Main`.
- Kết quả được so với `expected_output` theo quy tắc ở `api-design-testcase.md` (số thực có dung sai, còn lại so chính xác).
- Testcase bị chấm `wrong_answer` khi output không hợp lệ: không có dấu mốc, dấu mốc xuất hiện nhiều hơn một lần, phần sau dấu mốc lớn hơn 1 MB, hoặc không phải đúng một giá trị JSON. Ở Run và admin preview, `stderr` của testcase có thêm ghi chú "Kết quả trả về của hàm không hợp lệ..."; bài nộp chính thức không lưu `stderr` nên chỉ thấy `wrong_answer`.
- Dấu mốc được lưu ở `submission.result_marker` cùng `judge_tokens`, để worker chấm tiếp token cũ sau khi backend khởi động lại vẫn đọc đúng kết quả.
- Giới hạn: code sinh viên vẫn lấy được dấu mốc (đọc chính file nguồn). Cách này nâng mức khó để in giả kết quả chứ không chặn tuyệt đối; dù vậy in giả vẫn phải tự biết đáp án đúng của testcase ẩn.

## Chủ đề (tag)

- Mỗi Problem có 0–5 tag, không trùng nhau. Danh sách tag cố định, nạp sẵn bằng migration; chưa có API thêm/sửa tag.
- Request gửi danh sách **slug**: `"tags": ["array", "hash-table"]`. Response trả object: `{ "slug": "array", "name_vi": "Mảng", "name_en": "Array" }`, theo `sort_order`.
- Tag không ảnh hưởng tới việc chấm. Sao chép Problem vào Lesson thì sao chép cả tag. Phát hiện trùng đề khi import không xét tag.

### GET /tags — Danh sách tag

Mọi người dùng đã đăng nhập (Admin, Teacher, Student).

**Response 200 OK**

```json
[
  { "slug": "array", "name_vi": "Mảng", "name_en": "Array" },
  { "slug": "string", "name_vi": "Chuỗi", "name_en": "String" }
]
```

Danh sách v1 (theo thứ tự): `array`, `string`, `hash-table`, `math`, `sorting`, `two-pointers`, `stack`, `queue`, `linked-list`, `tree`, `graph`, `recursion`, `dynamic-programming`, `greedy`, `binary-search`, `simulation`.

## POST /problems/signature/preview — Xem trước starter code

Admin và Teacher. Không ghi database.

**Request body**: `{ "signature": { ... } }`

**Response 200 OK**

```json
{
  "supported_languages": ["python", "javascript", "c", "cpp", "java"],
  "starter_codes": { "python": "class Solution:\n    def twoSum(...", "javascript": "...", "c": "...", "cpp": "...", "java": "..." }
}
```

**Response lỗi**: 403 không phải Admin/Teacher; 422 chữ ký không hợp lệ (message chỉ rõ field, ví dụ `signature.params[1].type: kiểu "int[][][]" không được hỗ trợ`).

## POST /problems — Tạo Problem trong bank

**Request body**

| Field | Kiểu | Bắt buộc | Ghi chú |
|---|---|---|---|
| title | string | có | 1–255 ký tự; trim; không được rỗng |
| report | string \| null | không | Mã bài tùy chọn; được lưu trong `problem.report` và trả về qua field `code` |
| signature | object | có | Chữ ký hàm, xem mục "Chữ ký hàm" |
| tags | string[] | không | 0–5 slug tag, mặc định `[]` |
| description | string | có | Nội dung đề |
| constraints | string | có | Ràng buộc |
| level | string | có | Chỉ `easy`, `medium`, `hard` |
| time_limit_seconds | int | có | >= 1 |
| start_datetime | datetime | có | Phải có UTC offset; quyết định lúc mở đề |
| end_datetime | datetime | có | Phải có UTC offset; chỉ là hạn Submit; phải sau start |
| hint | string \| null | không | |
| complexity | string \| null | không | |
| testcases | array | có | Từ 10 đến 50 testcase tổng cộng, gồm ít nhất 3 mẫu (`is_sample=true`) và 5 hidden (`false`). `input` là mảng đối số, đúng số lượng và kiểu theo `signature.params`; `expected_output` đúng kiểu `signature.return_type` |

Các field cũ `function_name`, `starter_code`, `starter_codes` **không còn được nhận**: gửi lên trả 422 (`INVALID_FORMAT`).

### Lưu trữ trong database

- `problem.signature`: cột JSON (`NOT NULL`) chứa chữ ký đã chuẩn hoá.
- `problem.function_name`: luôn bằng `signature.function_name`, do service ghi; dùng cho phát hiện trùng đề và các màn hình cũ.
- `problem.practice_enabled` (mặc định `true`), `problem.source_problem_id`: xem "Quy ước".
- `problem.testcases_updated_at`: lần gần nhất testcase của bài bank đổi (kể cả chỉ đổi mẫu/ẩn). Bài nộp luyện tập vào hàng đợi trước mốc này không còn hiện kết quả từng testcase.
- `problem_tag(problem_id, tag_id)`: tag của Problem; bảng `tag` chứa danh sách tag cố định.
- `testcase.input` và `testcase.expected_output`: JSON-serialize. DB không còn cột loại testcase; response và file export luôn trả `input_type=json_args`, `expected_output_type=json`.
- Các cột cũ `problem.starter_codes`, `problem.start_format_code`, `testcase.input_type`, `testcase.expected_output_type` đã bị xoá (migration `c6d7e8f9a0b1`, chỉ chạy được khi mọi đề đã có `signature`, xem `problem-data-reset-guide.md`).

**Response 201 Created**: `ProblemDetailResponse`; `lesson_id`, `course_id` trả null cho Problem mới; `code` phản ánh giá trị `report` nếu được gửi, nếu không sẽ null.

`ProblemDetailResponse` gồm:

| Field | Ghi chú |
|---|---|
| signature | Chữ ký hàm. `null` chỉ với Problem cũ tạo trước khi chuyển sang chữ ký (cần import lại); khi đó `supported_languages = []` và `starter_codes = {}` |
| function_name | Bằng `signature.function_name` |
| tags | Danh sách object tag |
| supported_languages | Ngôn ngữ chấm được (xem mục "Hệ kiểu") |
| starter_codes | Starter code sinh ra cho từng ngôn ngữ trong `supported_languages` |
| starter_code | Starter Python (giữ cho client cũ; sẽ bỏ) |
| practice_enabled | bool. Bài có được đưa vào luyện tập không; chỉ có nghĩa với bài bank. `null` khi người gọi là Student |
| in_roadmap | bool. Bài đang nằm trong một chặng **đã công bố**, tức sinh viên có thể đã gặp. Bản sao trong lớp tính theo bài bank gốc; bản sao đã cắt liên kết (đổi chữ ký hoặc testcase) thì `false`. `null` khi người gọi là Student |
| testcases, total_number_testcase, submitted_count, ... | Như trước |

Run/Submit/Preview bằng ngôn ngữ ngoài `supported_languages` bị từ chối với `422 UNSUPPORTED_LANGUAGE`. Problem cũ chưa có `signature` thì Run/Submit/Preview trả `409 CONFLICT` "Bài tập cần được import lại theo định dạng mới".

Admin preview nhận ngôn ngữ và code, chạy toàn bộ testcase đã lưu.

Với Problem cũ chưa có `signature`, mọi thao tác cần chữ ký (thêm/sửa/upload/preview testcase, sửa bộ testcase qua PATCH) cũng trả `409` với cùng thông báo; sửa nội dung đề (tên, mô tả, tag...) vẫn được. Gửi `signature` mới kèm `testcases` qua PATCH là cách chuyển một đề cũ sang định dạng mới mà không cần xoá. Chỉ gửi `signature` mà không kèm `testcases` cho đề cũ trả `409` "Bài tập cũ cần gửi kèm testcases JSON khi thêm signature" (testcase stdin/stdout cũ không khớp chữ ký nào).

## Quyền dùng AI review

- `POST /ai/review`: chỉ Admin và Teacher được gọi để nhận review/gợi ý trên
  đoạn code tự do. Đây là review tham khảo, không thay đổi điểm hoặc Problem
  trong database.
- `POST /ai/review/{submission_id}`: chỉ Student được gọi cho bài nộp của chính
  mình sau khi đã đạt toàn bộ testcase, tối đa `AI_REVIEW_MAX_PER_PROBLEM` (mặc
  định 3) lượt mỗi bài tập; hết lượt trả 429 `AI_REVIEW_LIMIT_REACHED`. Chi tiết ở
  `ui-design-ai-review.md`.
- `POST /ai/problems/{problem_id}/review-preview`: Admin và Teacher được gọi sau
  khi đã chạy preview hợp lệ. Teacher chỉ được dùng với đề thư viện hoặc đề đã
  gắn trong Course do chính mình phụ trách.
- `GET /ai/test-connection`: chỉ Admin được gọi vì đây là thao tác kiểm tra cấu
  hình hệ thống, không cần hiển thị cho Teacher.

Trang chi tiết Problem bank của Teacher không cho sửa/xóa đề thư viện. Teacher
được xem nội dung, chạy toàn bộ testcase đã lưu và nhận AI review giống Admin;
với đề đã gắn lớp của mình, Teacher có thêm lối vào màn hình chỉnh sửa. Quyền
chỉnh sửa vẫn đi qua các endpoint Course/Lesson và bị từ chối nếu Course không
do Teacher đó phụ trách.

**Response lỗi**

| Status | Khi nào |
|---|---|
| 403 | Người gọi không phải Admin (Teacher cũng bị 403) |
| 422 | Field sai định dạng, level ngoài tập cho phép, lịch không hợp lệ, có field cũ `function_name`/`starter_code(s)` |
| 422 | `signature` không hợp lệ, tag không tồn tại/trùng/quá 5, hoặc testcase sai số đối số/sai kiểu (message có vị trí, ví dụ `Testcase #3, tham số target: cần int (số nguyên 32-bit; số lớn hơn hãy dùng long), nhận "5"`) |

## POST /courses/{course_id}/lessons/{lesson_id}/problems/new — Tạo Problem mới trong Lesson

Teacher (chủ Course) tạo bài mới gắn thẳng vào Lesson, **không** tạo bản nào trong bank.

**Request body**: giống `POST /problems`. `start_datetime`/`end_datetime` vẫn phải hợp lệ nhưng bị bỏ qua: lịch bài lấy theo Lesson (00:00 ngày bắt đầu → 23:59:59 ngày kết thúc, giờ Việt Nam). `total_number_assignment` của Lesson được đếm lại.

**Response 201 Created**: `ProblemDetailResponse` với `lesson_id` là Lesson đích và `course_id` là Course.

**Response lỗi**: 403 không phải Teacher (kể cả Admin) hoặc Teacher không phải chủ Course; 404 Course/Lesson không tồn tại hoặc Lesson không thuộc Course; 422 như `POST /problems`.

## POST /problems/import — Import nhiều Problem từ file JSON

Chỉ Admin gửi `multipart/form-data` với field `file`, file đuôi `.json`, tối đa 25 MB và 5.000 Problem mỗi lần. Nội dung chấp nhận một object Problem, một mảng Problem, hoặc object bọc `{ "problems": [...] }`. Mỗi Problem dùng cùng các field và validation như `POST /problems` (bắt buộc `signature`, tuỳ chọn `tags`, testcase JSON đúng kiểu). File format cũ (có `function_name`/`starter_codes`, không có `signature`) bị từ chối. File mẫu: [samples/problem-import-v2.json](samples/problem-import-v2.json).

Trước khi ghi database, hệ thống parse và validate toàn bộ file, đồng thời so nội dung chuẩn hóa với các Problem nguồn trong bank và các Problem khác trong cùng file. Nội dung được chuẩn hóa theo Unicode, chữ hoa/thường và khoảng trắng trên tên, tên hàm, mô tả và ràng buộc. Problem trùng không được import. Có thể gọi `POST /problems/import/preview` trước để xem số bài/testcase và lỗi validation hoặc trùng nội dung. Sau đó toàn bộ Problem, tag và testcase được tạo trong cùng một transaction; lỗi validation, trùng nội dung hoặc lỗi ghi dữ liệu sẽ không giữ lại bản ghi nào của file. Lỗi trả `422` kèm số thứ tự Problem và field đầu tiên bị lỗi.

### POST /problems/import/preview — Kiểm tra file trước khi import

Nhận cùng `multipart/form-data` như route import, nhưng không ghi database. Trả `valid`, tổng/đếm bài hợp lệ, tổng testcase (mẫu/hidden) và lỗi theo từng bài, bao gồm vị trí Problem bị lặp trong file hoặc trùng với bài nguồn đã có trong bank. Client chỉ nên bật bước xác nhận import khi `valid=true`.

**Response 201 Created**

```json
{
  "created_count": 1,
  "problems": [
    { "id": 42, "code": "ARR-001", "title": "Two Sum", "total_number_testcase": 10 }
  ]
}
```

**Response lỗi**: `403` nếu không phải Admin (kể cả Teacher); `422` nếu phần mở rộng, kích thước, cấu trúc JSON, dữ liệu Problem không hợp lệ hoặc nội dung trùng trong file/Problem bank. Đây là kiểm tra ứng dụng; không có ràng buộc unique ở database trong giai đoạn này. Phần diễn đạt khác nhau nhưng cùng ý nghĩa vẫn cần người quản trị review.

## GET /problems — Tìm kiếm Problem

**Query parameters**

| Field | Kiểu | Bắt buộc | Ghi chú |
|---|---|---|---|
| q | string | không | Tìm không phân biệt hoa thường trong title hoặc mã bài (`report`, trả ra dưới tên `code`) |
| level | string | không | `easy`, `medium`, `hard` |
| tag | string | không | Lặp được (`?tag=array&tag=string`). Lấy Problem có **ít nhất một** tag trong danh sách. Slug không tồn tại trả 422 |
| course_id | string | không | Giới hạn Problem thuộc Course |
| bank_only | bool | không | Mặc định `false`. `true` chỉ lấy bài trong bank (`lesson_id = null`, `exam_id = null`) |
| has_testcases | bool | không | Mặc định `false`. `true` chỉ lấy bài có ít nhất một testcase (bài gắn được vào Lesson) |
| page | int | không | Mặc định 1, >= 1 |
| page_size | int | không | Mặc định 20, từ 1 đến 100 |

Tham số `grading_mode` đã bị bỏ (chỉ còn một cách chấm).

Teacher thấy tất cả Problem trong bank và Problem thuộc Course mình tạo; Admin thấy tất cả Problem. Khi không truyền `course_id`, danh sách của Teacher gồm cả bank và các bài thuộc Course của mình. Nếu truyền `course_id`, kết quả chỉ gồm Problem đã gắn vào Lesson của Course đó, không gồm bài bank vì bài bank chưa thuộc Course. `course_id` là bộ lọc, không phải field của Problem list item. Response gồm `items`, `total`, `page`, `page_size`; item có id, `code` (giá trị `report`, null nếu chưa đặt), title, level, `lesson_id` (null với bài bank), tổng testcase, `tags`, `supported_languages`, `practice_enabled` và `in_roadmap` (nghĩa như trong `ProblemDetailResponse`).

Các bộ lọc được áp dụng ở DB trước khi phân trang nên `total` luôn khớp với danh sách đã lọc. Màn tạo/sửa buổi học dùng `bank_only=true&has_testcases=true` cho nhóm "Ngân hàng bài" và `course_id=<course>` cho nhóm "Bài trong lớp học này", tải thêm trang kế tiếp khi cuộn tới cuối danh sách.

**Response lỗi**: 403 không phải Admin/Teacher; 422 query sai kiểu/giới hạn, level hoặc tag không hợp lệ.

## GET /courses/{course_id}/lessons/{lesson_id}/problems/{problem_id} — Chi tiết Problem

**Response 200 OK**: `ProblemDetailResponse` (gồm `signature`, `tags`, `supported_languages`, `starter_codes`).

Student chỉ xem Problem từ `start_datetime` trở đi và chỉ nhận testcase mẫu. Sau `end_datetime`, Student vẫn xem được đề. Admin/Teacher có quyền Course nhận toàn bộ testcase.

**Response lỗi**: 403 không có quyền xem Course; 404 Problem không tồn tại/không thuộc Lesson hoặc chưa mở với Student.

## PATCH /courses/{course_id}/lessons/{lesson_id}/problems/{problem_id} — Cập nhật Problem

`PATCH /problems/{problem_id}` (bài bank, chỉ Admin) dùng cùng request body.

**Request body** (mọi field optional):

| Field | Kiểu | Ghi chú |
|---|---|---|
| title | string \| null | 1–255 ký tự; null bỏ qua |
| signature | object \| null | Chữ ký mới; null bỏ qua. Testcase (gửi kèm hoặc đang lưu) phải hợp lệ với chữ ký mới |
| tags | string[] \| null | Thay toàn bộ tag; `[]` xoá hết tag; null bỏ qua |
| description, constraints | string \| null | null bỏ qua |
| level | string \| null | `easy`, `medium`, `hard`; null bỏ qua |
| hint, complexity, report | string \| null | Có thể xóa bằng null; `report` được trả dưới tên `code` |
| time_limit_seconds | int \| null | Nếu gửi phải >= 1 |
| start_datetime, end_datetime | datetime \| null | Với Problem thuộc Lesson, các giá trị này không được áp dụng; lịch lấy theo Lesson |
| testcases | array \| null | Nếu gửi, phải có 10–50 testcase đúng kiểu theo chữ ký, ít nhất 3 mẫu và 5 hidden; thay toàn bộ danh sách; null bỏ qua |
| practice_enabled | bool \| null | Chỉ áp dụng cho bài bank; null bỏ qua. Bài trong Lesson gửi field này thì bị bỏ qua, không báo lỗi |

Các field lịch trên endpoint Lesson được bỏ qua; muốn đổi thời gian mở/đóng bài phải cập nhật ngày của Lesson. Tag và nội dung đề sửa được bất cứ lúc nào. Gửi `function_name`/`starter_code(s)` trả 422.

Khi Problem đã có Submission:

| Thay đổi | Bài trong Lesson | Bài bank |
|---|---|---|
| `signature` | 409 | 409 |
| Testcase, `time_limit_seconds` | 409, để điểm của lớp không lệch | Được sửa, trừ khi còn bài nộp `pending`/`processing`: 409 "Bài còn bài nộp đang chấm, vui lòng thử lại sau khi chấm xong" |

Luật cho bài bank áp dụng cho cả `POST /problems/{problem_id}/testcases`, `PUT` và `DELETE /problems/{problem_id}/testcases/{testcase_id}`. Sửa xong, dùng `POST /admin/practice/problems/{problem_id}/rejudge` để chấm lại các bài nộp chưa đạt. Bài nộp bị kẹt ở `processing` khoá việc sửa cho tới khi backend khởi động lại, xem [api-design-practice.md](api-design-practice.md#vận-hành).

Tắt `practice_enabled` khi bài đang nằm trong chặng đã công bố: 409.

**Response 200 OK**: `ProblemDetailResponse`.

**Response lỗi**: 403 không có quyền; 404 Problem không thuộc Lesson; 409 theo bảng trên, hoặc tắt luyện tập bài đang ở chặng công bố; 422 field không hợp lệ, chữ ký sai, testcase không khớp chữ ký, tag không hợp lệ, hoặc testcase dưới/trên giới hạn.

## DELETE /courses/{course_id}/lessons/{lesson_id}/problems/{problem_id} — Xóa Problem

**Response**: `204 No Content`.

Xóa Problem, tag và testcase của bản gắn Lesson; không xóa Problem nguồn trong bank. Bị chặn với 409 nếu đã có Submission. Lỗi khác: 403 không có quyền; 404 Problem không thuộc Lesson.

## DELETE /problems/{problem_id} — Xóa Problem trong bank

**Response**: `204 No Content`. Chỉ Admin. Bản sao trong các Lesson giữ nguyên, chỉ mất liên kết với bài nguồn.

**Response lỗi**: 403 không phải Admin; 404 không phải bài bank; 409 bài đã có Submission (ở khu luyện tập), hoặc đang nằm trong một chặng của lộ trình, kể cả chặng nháp.

## Chưa triển khai

Không có archive, import workbook, API quản lý tag, kiểu `ListNode`/`TreeNode`, hay trình so sánh riêng cho đề "trả về theo thứ tự bất kỳ". `report` là mã bài tùy chọn, không có ràng buộc unique; API trả field này với tên `code`. Phát hiện trùng khi import dựa trên tên/mô tả/tên hàm/ràng buộc đã chuẩn hóa, không thể nhận ra mọi trường hợp diễn đạt khác nhau nhưng cùng ý nghĩa.
