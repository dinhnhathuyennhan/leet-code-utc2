# Đề xuất: chấm bài thống nhất theo chữ ký hàm chung (signature)

Trạng thái: **đã chốt hướng** (05/12/2026); Task 1–7 đã code trên nhánh `feature/unified-signature`, chờ test lại và reset dữ liệu dev/prod (Task 6) trước khi deploy Task 7.

---

## Tóm tắt

Hiện hệ thống có **2 chế độ chấm** (stdin/stdout và harness theo `function_name`). Chế độ harness lại có **3 cách lấy chữ ký hàm** khác nhau tuỳ ngôn ngữ, và không hỗ trợ Java. Đề xuất này đưa mọi bài về **một chế độ duy nhất, giống LeetCode**:

> Mỗi đề lưu **một chữ ký hàm không phụ thuộc ngôn ngữ** (tên hàm, tên và kiểu từng tham số, kiểu trả về). Từ chữ ký đó, hệ thống **tự sinh** starter code giống LeetCode (Python/C++/Java: class `Solution` bọc ngoài method; JavaScript: `var f = function`; C: hàm thường) và driver chấm cho từng ngôn ngữ trong 5 ngôn ngữ Python, JavaScript, C, C++, Java mà chữ ký đó biểu diễn được.

| | Trước | Sau |
|---|---|---|
| Chế độ chấm | stdin/stdout **hoặc** harness | chỉ harness theo chữ ký |
| Nguồn chữ ký | Python/JS: gọi theo tên lúc chạy; C/C++: regex đọc starter code | cột `signature` (JSON) |
| Java | chỉ chạy được stdin/stdout | đầy đủ như 4 ngôn ngữ còn lại |
| Starter code | giảng viên viết tay từng ngôn ngữ | sinh tự động, **không cho sửa tay** |
| Kiểm tra testcase | chỉ kiểm tra là JSON hợp lệ | kiểm tra **đúng số tham số, đúng kiểu** ngay khi lưu |
| Phân loại đề | không có | **chủ đề (tag)** nhiều-nhiều, lọc được ở ngân hàng đề |
| Ngôn ngữ của một đề | tuỳ starter nào dựng được harness | **tự suy ra từ kiểu trong chữ ký** (đề dùng kiểu cơ bản thì đủ 5) |

### Các điểm đã chốt

1. **Không viết migration chuyển dữ liệu đề.** Đề trên dev và prod đều có sẵn file JSON để import. Quy trình là xoá sạch đề cũ, đổi file JSON sang format mới rồi import lại.
2. **Không cho sửa tay starter code.** Starter code luôn được sinh từ chữ ký.
3. **File import JSON đổi theo schema mới** (bắt buộc có `signature`), không nhận format cũ.
4. **Không bắt buộc mỗi đề hỗ trợ đủ 5 ngôn ngữ.** Mỗi kiểu trong hệ kiểu có danh sách ngôn ngữ hỗ trợ (mục 3). Ngôn ngữ của một đề được **hệ thống tự suy ra** bằng giao các danh sách đó trên mọi tham số và kiểu trả về. Ví dụ đề có tham số kiểu `any` (dict, tuple trộn kiểu...) chỉ có Python và JavaScript; ngôn ngữ không biểu diễn được kiểu thì bị bỏ qua, không sinh starter và không cho nộp. Giảng viên không phải chọn ngôn ngữ bằng tay.
5. **Thêm chủ đề (tag) cho đề** trong cùng đợt đổi schema này (mục 2.3). Một đề có nhiều tag; danh sách tag v1 cố định, được nạp sẵn bằng migration. Tag chỉ dùng để phân loại và lọc, không ảnh hưởng tới việc chấm.
6. **`ListNode` / `TreeNode` để sang v2**, sau khi các kiểu cơ bản đã chấm ổn trên cả 5 ngôn ngữ.

---

## 1. Hiện trạng và vấn đề

Code liên quan: `harness.py` (810 dòng, đã xoá ở Task 7), [testcase_format.py](../../backend/app/modules/testcases/testcase_format.py), `judge0/service.py::_build_source`.

- **Hai chế độ chấm** kéo theo hai định dạng testcase (`stdin`/`stdout` và `json_args`/`json`), hai cách so kết quả và hai danh sách ngôn ngữ khác nhau. Trình soạn đề và trang testcase ở FE đều phải rẽ nhánh theo chế độ.
- **Chữ ký hàm bị đoán từ code.** C/C++ dùng khoảng 400 dòng regex (`_parse_cpp_signature`, `_parse_c_signature`, `_c_type_kind`) và cách này dễ vỡ (ví dụ `struct Point` từng bị nhận thành `int`). Với Java thì gần như không làm được theo cách này.
- **Testcase sai kiểu chỉ lộ ra khi sinh viên nộp bài.** Ví dụ testcase truyền `"5"` cho tham số `int`: Python vẫn chạy được, còn C++ thì lỗi.

## 2. Thiết kế dữ liệu

### 2.1. Cột mới `problem.signature` (JSON)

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

Ràng buộc:
- `function_name` và `params[].name` phải là identifier ASCII, không trùng từ khoá của **cả 5 ngôn ngữ** (mở rộng `validate_function_name` hiện có, thêm từ khoá Java) và không bắt đầu bằng `__cham`. Tên tham số không được trùng nhau. `function_name` không được là `main`.
- Tên tham số không được kết thúc bằng `Size`, và không được là `returnSize` hay `returnColumnSizes`, vì C sẽ sinh thêm các tham số này (mục 3).
- `params` có từ 0 đến 10 phần tử.
- `type` và `return_type` phải thuộc hệ kiểu ở mục 3. `return_type` được phép là `void`. Khi đó, giống LeetCode, kết quả được so là giá trị tham số đầu tiên sau khi gọi (hàm sửa tại chỗ); hàm `void` không có tham số thì kết quả là `null`.

### 2.2. Các cột cũ

- `function_name`: giữ lại và luôn bằng `signature.function_name` (service tự ghi). Nhờ vậy phần chống trùng đề và các response FE đang đọc field này không phải sửa.
- `starter_codes`: response vẫn trả field này, gồm các ngôn ngữ đề hỗ trợ, nhưng được **sinh từ `signature`** khi đọc. Cột này ngừng được ghi và sẽ xoá ở task 7.
- `start_format_code`: xoá ở task 7.
- `testcase.input_type` / `expected_output_type`: chỉ còn `json_args` / `json`. Xoá ở task 7.

### 2.3. Chủ đề (tag)

Hai bảng mới:

```
tag
  tag_id      int PK (tự tăng)
  slug        varchar(50) UNIQUE NOT NULL   -- "array", "linked-list"; dùng trong API và file JSON
  name_vi     varchar(100) NOT NULL         -- "Mảng"
  name_en     varchar(100) NOT NULL         -- "Array"
  sort_order  int NOT NULL                  -- thứ tự hiện trên giao diện

problem_tag
  problem_id  int FK → problem.problem_id   ON DELETE CASCADE
  tag_id      int FK → tag.tag_id
  PRIMARY KEY (problem_id, tag_id)
  INDEX (tag_id)                            -- lọc đề theo tag
```

- Dùng bảng nối thay vì cột JSON vì cần lọc nhanh "đề có tag X", và truy vấn phải chạy được cả trên SQLite (môi trường test).
- `problem_tag` có `ON DELETE CASCADE` theo `problem`: xoá đề thì tag của đề tự mất, không phải xử lý riêng như `testcase`/`submission`.
- **Danh sách tag v1** được migration nạp sẵn (slug ⇒ tên tiếng Việt):
  - `array` Mảng
  - `string` Chuỗi
  - `hash-table` Bảng băm
  - `math` Toán
  - `sorting` Sắp xếp
  - `two-pointers` Hai con trỏ
  - `stack` Ngăn xếp
  - `queue` Hàng đợi
  - `linked-list` Danh sách liên kết
  - `tree` Cây
  - `graph` Đồ thị
  - `recursion` Đệ quy
  - `dynamic-programming` Quy hoạch động
  - `greedy` Tham lam
  - `binary-search` Tìm kiếm nhị phân
  - `simulation` Mô phỏng

  Chưa có màn hình để Admin thêm/sửa tag. Muốn thêm tag thì viết migration mới.
- Mỗi đề có từ 0 đến 5 tag, không trùng nhau.
- `copy_problems_to_lesson` (sao chép đề từ ngân hàng vào buổi học) **sao chép cả tag**.
- Bộ phát hiện trùng đề (`deduplication.py`) không xét tag.

## 3. Hệ kiểu v1

| Kiểu | JSON | Python | JavaScript | C++ | Java | C (tham số) |
|---|---|---|---|---|---|---|
| `int` | số nguyên trong khoảng 32-bit | `int` | `number` | `int` | `int` | `int x` |
| `long` | số nguyên trong khoảng 64-bit, \|x\| ≤ 2^53 | `int` | `number` | `long long` | `long` | `long long x` |
| `double` | số | `float` | `number` | `double` | `double` | `double x` |
| `bool` | `true`/`false` | `bool` | `boolean` | `bool` | `boolean` | `bool x` |
| `char` | chuỗi đúng 1 ký tự ASCII | `str` | `string` | `char` | `char` | `char x` |
| `string` | chuỗi | `str` | `string` | `string` | `String` | `char* x` |
| `T[]` (T là kiểu vô hướng ở trên) | mảng | `List[T]` | `T[]` | `vector<T>` | `T[]` | `T* x, int xSize` |
| `T[][]` | mảng của mảng | `List[List[T]]` | `T[][]` | `vector<vector<T>>` | `T[][]` | `T** x, int xSize, int* xColSize` |
| `void` (chỉ dùng làm kiểu trả về) | tham số đầu sau khi gọi (không có tham số ⇒ `null`) | `None` | `void` | `void` | `void` | `void` |
| `any` | JSON bất kỳ | `Any` | `*` (JSDoc) | — | — | — |

**Ngôn ngữ hỗ trợ theo kiểu.** Mọi kiểu trong bảng trên, trừ `any`, đều hỗ trợ đủ 5 ngôn ngữ. `any` chỉ hỗ trợ Python và JavaScript. `supported_languages(signature)` = giao các tập ngôn ngữ của mọi kiểu xuất hiện trong chữ ký. Kết quả phải còn ít nhất 1 ngôn ngữ, nếu không chữ ký bị từ chối. Khi thêm kiểu mới ở v2 (ví dụ `map<string,int>` cho Python/JS/C++/Java nhưng không có C), chỉ cần khai báo thêm tập ngôn ngữ của kiểu đó, không phải sửa logic.

Kiểu `any` dùng cho các đề có dữ liệu không đồng nhất (dict, tuple, union..., thường là đề HumanEval). Với kiểu này, giá trị testcase chỉ cần là JSON hợp lệ và kết quả được so như JSON bình thường. `any` có thể nằm trong mảng, ví dụ `any[]`.

Ghi chú:
- **Kiểu trả về trong C** theo quy ước LeetCode:
  - trả `T[]` ⇒ `T* f(..., int* returnSize)`
  - trả `T[][]` ⇒ `T** f(..., int* returnSize, int** returnColumnSizes)`
  - trả `string` ⇒ `char*`
  - `bool` lấy từ `<stdbool.h>`
- **`long` bị giới hạn |x| ≤ 2^53**, vì `number` của JavaScript chỉ chính xác tới mức đó. Điều kiện này được kiểm tra khi lưu testcase, để đề chạy đúng trên mọi ngôn ngữ nó hỗ trợ.
- **`int` vượt 32-bit** thì testcase bị từ chối ngay khi lưu. Giảng viên phải đổi tham số sang `long`.
- **`char` chỉ nhận ASCII**: `char` của C/C++ là 1 byte, nên ký tự có dấu tiếng Việt phải dùng `string`.
- `ListNode`, `TreeNode`, `map<...>` và kiểu `List<...>` của Java để sang v2 nếu cần.

## 4. Sinh code

Phần sinh code nằm trong một gói mới, thay cho `harness.py`:

```
backend/app/modules/submissions/judge0/signature/
  types.py        # parse chuỗi kiểu ("int[][]") ⇒ cấu trúc; validate giá trị JSON theo kiểu
  starter.py      # signature ⇒ starter code từng ngôn ngữ
  drivers/
    python.py  javascript.py  c.py  cpp.py  java.py   # signature + code SV + marker ⇒ source hoàn chỉnh
  runtime/        # runtime nhúng vào source (bộ đọc/ghi JSON) cho C, C++, Java
```

### 4.1. Starter code sinh ra (ví dụ `twoSum`)

Giống hệt LeetCode: Python, C++, Java có class `Solution` bọc ngoài; JavaScript dùng `var <tên> = function(...)`; C là hàm thường.

```python
class Solution:
    def twoSum(self, nums: List[int], target: int) -> List[int]:
        pass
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

Giống LeetCode, starter code **không có dòng include/import**. Driver tự thêm sẵn các thư viện hay dùng: `from typing import *` với Python, `<bits/stdc++.h>` và `using namespace std` với C++, `java.util.*` với Java, `stdio/stdlib/string/stdbool` với C.

### 4.2. Driver theo từng ngôn ngữ

Mọi driver giữ các cơ chế đang có:
- đọc mảng đối số JSON từ stdin;
- chuyển `stdout` của sinh viên sang `stderr` trong lúc gọi hàm, để lệnh `print` debug không làm hỏng kết quả;
- in **dấu mốc ngẫu nhiên** (`new_result_marker`, LCUTC2-73) rồi in kết quả dạng JSON;
- lấy kết quả bằng `extract_result`.

Khác biệt là driver được **sinh theo kiểu đã biết** thay vì đoán kiểu.

- **Python**: thêm 1 dòng prelude `from typing import *` lên trước code sinh viên. Phần lọc traceback chỉ giữ các dòng thuộc code sinh viên phải trừ đi 1 dòng lệch do prelude. Driver gọi `Solution().<name>(*args)`.
- **JavaScript**: driver gọi hàm `<name>(...args)` (như driver hiện tại) và ghi kết quả bằng `JSON.stringify`.
- **C++**: dùng lại phần đọc/ghi JSON của `_CPP_RUNTIME`. Driver sinh trực tiếp các dòng như `vector<int> a0 = __cham::from<vector<int>>(args[0]);`. Bỏ phần dò template `traits`/`call_method` và toàn bộ regex.
- **C**: dùng lại phần đọc JSON của `_C_RUNTIME`. Driver sinh trực tiếp phần `malloc` mảng và các biến `xSize`, `xColSize`, `returnSize`, `returnColumnSizes`. Bỏ `_parse_c_signature` và `_c_type_kind`.
- **Java** (mới). Judge0 (id 62, OpenJDK 13) biên dịch file `Main.java`, nên:
  1. Driver là `public class Main`. Lớp của sinh viên là `class Solution` không có `public`. Nếu sinh viên gõ `public class Solution`, driver tự bỏ chữ `public`.
  2. Các dòng `import ...;` sinh viên tự thêm được chuyển lên đầu file.
  3. Nhúng một runtime JSON nhỏ (lớp `__ChamJson`, khoảng 150 dòng). Không dùng reflection, vì kiểu đã biết trước.
  4. Phần sinh ra cho `twoSum`:
     ```java
     List<Object> __a = (List<Object>) __ChamJson.parse(stdin);
     int[] a0 = __ChamJson.toIntArr(__a.get(0));
     int a1 = __ChamJson.toInt(__a.get(1));
     PrintStream __out = System.out; System.setOut(System.err);
     int[] __r = new Solution().twoSum(a0, a1);
     System.setOut(__out);
     __out.print(MARKER + __ChamJson.write(__r));
     ```
  5. Runtime không dùng cú pháp mới hơn Java 13 (record, text block, `switch` dạng biểu thức).

### 4.3. So kết quả

Giữ `json_outputs_match`: số thực so có dung sai, các kiểu còn lại so chính xác. Vì đã biết `return_type`, kết quả được chuẩn hoá trước khi so. Ví dụ Python trả `1` cho kiểu `double` vẫn khớp `1.0`; C trả `bool` dạng `0`/`1` thì driver đã in thành `false`/`true`.

## 5. Thay đổi API (cập nhật `api-design-problem.md`, `api-design-testcase.md`, `use-cases-problem.md`)

- `POST /problems`, `PATCH /problems/{id}`, tạo bài và sửa bài trong Lesson, `POST /problems/import`, `POST /problems/import/preview`:
  - **Thêm** `signature` (bắt buộc khi tạo, tuỳ chọn khi sửa).
  - **Thêm** `tags: ["array", "hash-table"]` (tuỳ chọn, mặc định rỗng). Slug không có trong bảng `tag`, trùng nhau hoặc quá 5 tag thì trả 422. Khi sửa: gửi `tags` thì thay toàn bộ tag cũ, không gửi thì giữ nguyên.
  - **Bỏ** `function_name`, `starter_code` và `starter_codes` khỏi request. Gửi lên thì trả 422, để client không tưởng là đã lưu.
  - Testcase chỉ còn dạng JSON: `input` là mảng đối số, `expected_output` là giá trị trả về. Sai kiểu thì 422 kèm vị trí, ví dụ `Testcase #3, tham số target: cần int (số nguyên 32-bit; số lớn hơn hãy dùng long), nhận "5"`.
- **Thêm** `POST /problems/signature/preview`: nhận `signature`, trả `supported_languages` và starter code của các ngôn ngữ đó, hoặc lỗi validate. FE dùng route này để xem trước khi soạn đề, nhờ đó chỉ có một nơi sinh code.
- Response `ProblemDetailResponse`: thêm `signature`; giữ `function_name` và `starter_codes` (sinh ra); `supported_languages` = ngôn ngữ suy ra từ chữ ký ∩ `config.LANGUAGES` (ngôn ngữ bị gỡ qua `JUDGE_LANGUAGES` thì không có). Run/Submit bằng ngôn ngữ ngoài danh sách này trả lỗi như hiện tại.
- Response `ProblemDetailResponse` và `ProblemListItemResponse` thêm `tags: [{ "slug", "name_vi", "name_en" }]`.
- `GET /problems`: **bỏ** tham số `grading_mode` (chỉ còn một chế độ); **thêm** tham số `tag` (lặp được, ví dụ `?tag=array&tag=string`), lọc đề có **ít nhất một** tag trong danh sách.
- **Thêm** `GET /tags` (Admin, Teacher, Student): trả danh sách tag theo `sort_order`.
- Không cho sửa `signature` của đề **đã có bài nộp** (409), vì bài nộp cũ sẽ không còn khớp chữ ký mới. Tag thì sửa lúc nào cũng được.

## 6. Dữ liệu: xoá đề cũ rồi import lại (không có migration dữ liệu)

- **Đổi file JSON sang format mới** bằng script offline `tools/convert_problem_json.py`. Script chỉ đọc file JSON cũ và ghi ra file JSON mới, không đụng tới DB.
  - Suy `signature` từ type hint trong starter Python bằng `ast`: `int` ⇒ `int` (hoặc `long` nếu testcase có giá trị vượt 32-bit), `float` ⇒ `double`, `str` ⇒ `string`, `bool` ⇒ `bool`, `List[...]` ⇒ `[]`.
  - Nếu không có type hint thì suy kiểu từ giá trị testcase.
  - Sau khi suy, validate lại toàn bộ testcase theo kiểu vừa suy ra.
  - Gặp `Dict`, `Tuple`, `Any`, `Union`, `Optional` hoặc kiểu lẫn lộn giữa các testcase thì vị trí đó thành `any`. Đề vẫn chuyển được nhưng chỉ còn Python/JS, và được liệt kê trong báo cáo để nhóm xem có muốn đổi sang kiểu cụ thể cho đủ 5 ngôn ngữ không.
  - Đề stdin (không có hàm để suy chữ ký) không chuyển được, được ghi vào báo cáo để nhóm viết lại thành dạng hàm hoặc bỏ.
  - Hàm trả về `None` có tham số cũng không tự chuyển: format mới so tham số đầu sau khi gọi (mục 2.1), còn `expected_output` cũ là `null`. Đề được ghi vào báo cáo để sửa tay.
- **Xoá đề cũ** bằng script `tools/clear_problems.py`. Bảng `testcase`, `submission`, `ai_review_usage` có khoá ngoại tới `problem` mà không có `ON DELETE CASCADE`, nên script xoá theo đúng thứ tự trong một transaction, rồi đếm lại `lesson.total_number_assignment`. Mặc định script chỉ in số dòng sẽ xoá (dry-run); phải truyền `--yes` mới thực sự xoá.
- **Thứ tự trên mỗi môi trường**: `pg_dump` backup ⇒ deploy code mới (chạy migration) ⇒ `clear_problems.py --yes` ⇒ import file JSON mới vào bank ⇒ chạy thử. Làm trên dev trước, prod sau. Prod chỉ làm khi nhóm xác nhận.

## 7. Frontend

- Trình soạn đề (`session-problem-editor.tsx`, `admin-problem-editor.tsx`), `problem-import-dialog.tsx`: thay ô nhập `function_name` và các tab starter code bằng **form chữ ký** gồm tên hàm, danh sách tham số (tên + dropdown kiểu) và kiểu trả về, kèm khung **xem trước** starter code các ngôn ngữ được hỗ trợ (chỉ đọc, gọi `/problems/signature/preview`). Nếu chữ ký làm mất ngôn ngữ (ví dụ dùng `any`), form hiện rõ "Đề này chỉ hỗ trợ: Python, JavaScript".
- Trang làm bài của sinh viên và các nơi hiện danh sách ngôn ngữ: chỉ hiện ngôn ngữ trong `supported_languages` (FE đang đọc field này nên chủ yếu là kiểm tra lại).
- Trang testcase (`admin-problem-testcases.tsx`, `session-edit-page.tsx`): bỏ nhánh stdin, hiện tên và kiểu của từng tham số làm gợi ý.
- `lib/types/course.ts`, `lib/types/admin.ts`: thêm kiểu `ProblemSignature`; bỏ các field request đã bị gỡ. Cập nhật MSW handler, test và các fixture E2E (`e2e/student/_support/world.ts`).
- `code-editor.tsx`, `lib/helpers/languages.ts`: Java có starter code như mọi ngôn ngữ khác.
- **Tag**:
  - ô chọn nhiều tag (tối đa 5) trong form soạn đề;
  - bộ lọc theo tag ở trang ngân hàng đề của Admin và Teacher, và ở hộp chọn đề từ ngân hàng (`problem-bank-picker.tsx`), thay cho bộ lọc chế độ chấm `grading_mode`;
  - hiện tag (tên theo ngôn ngữ giao diện) trên danh sách đề, trang chi tiết đề và trang làm bài của sinh viên.

## 8. Hiệu năng

Mỗi testcase là một lần chạy riêng trên Judge0. Với Java, JVM mất khoảng 0,5–1 giây chỉ để khởi động cho mỗi lần chạy. v1 giữ nguyên cách chạy từng testcase. Task 3 sẽ đo trên EC2 và chỉnh `cpu_time_factor`/`memory_limit_kb` cho Java trong `config.LANGUAGES` (không vượt trần `judge0.conf`). Nếu kết quả đo quá chậm, có thể để sang v2 phương án gộp nhiều testcase vào một lần chạy như LeetCode.

## 9. Kế hoạch triển khai

Nguyên tắc để không làm hỏng hệ thống đang chạy:
- **Task 1–3 chỉ thêm code mới**, chưa nối vào luồng chấm. Hệ thống hiện tại chạy y nguyên.
- **Task 4 và 5 là lúc chuyển sang chế độ mới.** Hai task này đổi API, nên phải merge vào `develop` liền nhau và cùng lên `main` trong một lần.
- **Task 6 đụng dữ liệu**: luôn backup trước, chạy dry-run trước, và prod chỉ làm khi nhóm xác nhận.
- **Task 7 xoá code cũ** sau khi dev và prod đã chạy ổn với đề mới.
- Mỗi task là một PR vào `develop`, chạy đủ các bước CI (`ruff`, `pytest`; `lint`, `tsc`, `npm test`, `build`).

### Task 1: Docs (nhánh `docs/unified-signature`)
- Cập nhật `api-design-problem.md`, `api-design-testcase.md`, `use-cases-problem.md` theo mục 5: request và response mới, mã lỗi, bảng hệ kiểu, bảng starter code 5 ngôn ngữ, tag (`GET /tags`, field `tags`, bộ lọc `?tag=`, bỏ `grading_mode`).
- Bỏ câu "chưa có Topic" trong `use-cases-problem.md` và `api-design-problem.md`.
- Thêm một file JSON mẫu ở format mới (có `signature` và `tags`) (`docs/samples/problem-import-v2.json`), dùng làm chuẩn cho script đổi file và cho test import.
- **Ảnh hưởng hệ thống**: không có, chỉ sửa docs.

### Task 2: Hệ kiểu và starter code (nhánh `feature/signature-types`)
- Tạo `signature/types.py`:
  - parse chuỗi kiểu;
  - `validate_signature(sig)`;
  - `validate_value(value, type)` với thông báo lỗi tiếng Việt có vị trí;
  - `validate_testcase(sig, input, expected)`.
- Bảng ngôn ngữ hỗ trợ theo kiểu và hàm `supported_languages(sig)` (mục 3).
- Tạo `signature/starter.py`: `generate_starters(sig) -> dict[lang, str]` cho các ngôn ngữ đề hỗ trợ, theo mục 4.1.
- Unit test: mỗi kiểu × giá trị đúng/sai, chữ ký sai (trùng tên, từ khoá, hậu tố `Size`...), snapshot starter code của vài chữ ký điển hình.
- **Ảnh hưởng hệ thống**: không có. Code mới chưa được gọi từ đâu.

### Task 3: Driver 5 ngôn ngữ (nhánh `feature/signature-drivers`)
- Tạo `signature/drivers/*.py` và `signature/runtime/*`:
  - `build_source(sig, language, student_code, marker) -> str`;
  - Python, JS, C, C++ viết lại theo mục 4.2, tái sử dụng phần runtime JSON đã chạy tốt của `harness.py`;
  - Java viết mới.
- Viết lời giải mẫu cho một **bộ đề kiểm thử** phủ mọi kiểu ở mục 3 (tham số và kiểu trả về, gồm `void`, mảng 2 chiều, mảng rỗng, chuỗi có dấu tiếng Việt) bằng mọi ngôn ngữ mà từng kiểu hỗ trợ (đề `any` chỉ Python/JS).
- Unit test: snapshot source sinh ra; kiểm tra `extract_result`; Python và JS chạy thật được trên máy local (có `python`/`node`).
- Mở rộng `tools/live_judge_check.py`: chạy bộ đề kiểm thử trên **Judge0 thật (EC2)** cho cả 5 ngôn ngữ, yêu cầu Accepted hết; kèm vài ca Wrong Answer, Runtime Error, Compile Error, TLE. Đo thời gian Java và chỉnh giới hạn Java trong `config.py` nếu cần.
- **Ảnh hưởng hệ thống**: không có. `harness.py` cũ vẫn là thứ đang chấm bài.

### Task 4: Backend chuyển sang chữ ký (nhánh `feature/signature-backend`)
- **Một** Alembic migration cho cả đợt:
  - thêm cột `problem.signature` (JSON, nullable, vì đề cũ chưa có giá trị cho tới khi bị xoá ở task 6);
  - tạo bảng `tag` và `problem_tag` (mục 2.3), nạp sẵn 16 tag v1.
- Tag:
  - model `Tag`, `ProblemTag` trong `entities.py`;
  - module mới `app/modules/tags/` (`service.py`: lấy danh sách tag, chuyển slug ⇒ tag và báo lỗi slug lạ);
  - route `GET /tags` (`app/api/tags.py`, đăng ký trong `router.py`);
  - ghi và đọc tag trong tạo, sửa, import đề; `copy_problems_to_lesson` sao chép tag;
  - `list_problems` lọc theo `tag`, bỏ `grading_mode`. Đọc tag cho cả trang danh sách bằng một truy vấn gộp, không truy vấn riêng từng đề.
- `problems/schemas.py`: request nhận `signature`, gửi `function_name`/`starter_code(s)` thì 422; validate testcase bằng `validate_testcase`. Response thêm `signature`, `starter_codes` sinh ra.
- `problems/service.py`, `importer.py`, `deduplication.py`, `testcases/service.py`, `testcase_import.py`, `testcase_format.py`: chỉ nhận testcase JSON; ghi `function_name = signature.function_name`; chặn sửa `signature` khi đã có bài nộp (409).
- Thêm route `POST /problems/signature/preview` (Admin, Teacher).
- `judge0/service.py`: `_build_source` dùng `signature.drivers.build_source`; `supported_languages` suy ra từ chữ ký (mục 3, 5).
- **Đề cũ chưa có `signature`** (chỉ tồn tại tới khi bị xoá ở task 6): vẫn xem được, nhưng Run và Submit trả lỗi rõ ràng "Đề cần được import lại", không làm treo hàng đợi chấm.
- Cập nhật test (`builders.py` và các test problem, testcase, submission, import) sang format mới.
- **Ảnh hưởng hệ thống**: đây là thay đổi phá vỡ API. FE cũ sẽ không tạo được đề, nên task 5 phải merge ngay sau.

### Task 5: Frontend (nhánh `feature/signature-frontend`)
- Làm theo mục 7: form chữ ký, xem trước starter code, trang testcase theo kiểu, bỏ nhánh stdin, chọn và lọc tag, cập nhật type, MSW, test, fixture E2E.
- Chạy `npm run test:e2e:student` trên máy có BE, FE và Judge0 để kiểm tra luồng tạo đề ⇒ sinh viên nộp bằng 5 ngôn ngữ.
- **Ảnh hưởng hệ thống**: sau task 4 và 5, `develop` chạy hoàn toàn bằng chế độ mới.

### Task 6: Đổi file JSON và làm lại dữ liệu (nhánh `chore/signature-data`)
- Script `tools/convert_problem_json.py` (mục 6): chạy trên các file JSON đề của nhóm, xuất file mới và báo cáo đề cần xử lý tay. Nhóm sửa hoặc bỏ các đề trong báo cáo. Field `tags` được để rỗng, nhóm tự gắn tag trong file trước khi import hoặc gắn sau trên giao diện.
- Script `tools/clear_problems.py` (dry-run mặc định, `--yes` mới xoá). Mặc định chỉ xoá đề `signature` NULL, `--all` xoá mọi đề.
- Quy trình và lệnh cụ thể cho dev, prod: [problem-data-reset-guide.md](../problem-data-reset-guide.md).
- **Dev**: backup ⇒ deploy ⇒ clear ⇒ import ⇒ chạy `live_judge_check` và nộp thử vài đề bằng 5 ngôn ngữ.
- **Prod**: lặp lại như dev sau khi nhóm xác nhận. Mình chỉ đưa lệnh, không tự chạy trên DB thật.
- **Ảnh hưởng hệ thống**: mất toàn bộ đề, testcase, bài nộp và lượt AI review cũ (đã chốt ở điểm 1 phần Tóm tắt). Bản backup giữ lại để tra cứu khi cần.

### Task 7: Dọn dẹp (nhánh `refactor/remove-legacy-harness`)
- Xoá `harness.py` cũ (giữ `extract_result`, `json_outputs_match`, `new_result_marker` bằng cách chuyển sang gói mới), nhánh stdin trong `judge0/service.py` và `testcase_format.py`, `text_outputs_match`, `validate_starter_codes`.
- Migration: `signature` thành `NOT NULL`; xoá `start_format_code`, `starter_codes`, `testcase.input_type`, `testcase.expected_output_type`.
- Sửa `live_judge_check.py` để không còn phụ thuộc `harness.py`. Cập nhật `.claude/context/architecture.md`.
  - Đã làm: migration `c6d7e8f9a0b1` có chặn trước (còn đề `signature` NULL hoặc JSON `null` thì dừng, không đổi gì). Các ca chống giả kết quả chuyển sang `tests/unit/modules/submissions/test_signature_result.py`. API vẫn trả `input_type=json_args`/`expected_output_type=json` cố định để giữ contract.
  - Khác dự kiến: `live_judge_check.py` vẫn giữ các mẫu stdin gửi **thẳng** lên Judge0 (không qua luồng chấm) vì chúng kiểm tra Judge0 và việc chuẩn hoá verdict/base64 cho từng ngôn ngữ; chỉ bỏ phụ thuộc `harness.py`.
  - Bài nộp có `judge_tokens` mà không có `result_marker` (tạo trước LCUTC2-73) giờ được chấm lại từ đầu với dấu mốc mới, thay vì dùng dấu mốc cố định cũ.
- **Ảnh hưởng hệ thống**: chỉ chạy sau khi dev và prod đã có `signature` cho mọi đề, nếu không migration `NOT NULL` sẽ lỗi.

## 10. Danh sách file dự định thay đổi

Ký hiệu: **[mới]** tạo mới, **[sửa]** sửa, **[xoá]** xoá. Số trong ngoặc là task.

### Backend

| File | Thay đổi |
|---|---|
| `app/modules/submissions/judge0/signature/__init__.py`, `types.py` | [mới] (2) Hệ kiểu, validate chữ ký, validate testcase, `supported_languages(sig)` |
| `.../signature/starter.py` | [mới] (2) Sinh starter code theo ngôn ngữ |
| `.../signature/drivers/{python,javascript,c,cpp,java}.py` | [mới] (3) Sinh source hoàn chỉnh cho từng ngôn ngữ |
| `.../signature/runtime/` (C, C++, Java) | [mới] (3) Bộ đọc/ghi JSON nhúng vào source. Phần C/C++ chuyển từ `_C_RUNTIME`/`_CPP_RUNTIME` |
| `.../signature/result.py` | [mới] (7) Nơi mới của `new_result_marker`, `extract_result`, `json_outputs_match`, chuyển từ `harness.py` |
| `app/modules/submissions/judge0/harness.py` | [sửa] (4) Không còn được gọi từ luồng chấm, [xoá] (7) |
| `app/modules/submissions/judge0/service.py` | [sửa] (4) `_build_source` dùng driver mới; lỗi "Đề cần được import lại" khi thiếu `signature`; (7) bỏ nhánh stdin, `text_outputs_match` |
| `app/modules/submissions/service.py`, `schemas.py` | [sửa] (4) `problem_function_name` lấy từ `signature`; kiểm tra lại ngôn ngữ hợp lệ |
| `app/models/entities.py` | [sửa] (4) `Problem.signature`, model `Tag`, `ProblemTag`; (7) bỏ `start_format_code`, `starter_codes`, `Testcase.input_type`, `expected_output_type` |
| `alembic/versions/<mới>_signature_and_tags.py` | [mới] (4) Cột `signature`, bảng `tag`, `problem_tag`, dữ liệu tag v1 |
| `alembic/versions/<mới>_drop_legacy_grading.py` | [mới] (7) `signature` NOT NULL, xoá các cột cũ |
| `app/modules/problems/schemas.py` | [sửa] (4) Request: `signature`, `tags`, bỏ `function_name`/`starter_code(s)`, testcase JSON theo kiểu. Response: `signature`, `tags`, `starter_codes` sinh ra |
| `app/modules/problems/service.py` | [sửa] (4) Ghi `signature` và tag; 409 khi sửa chữ ký của đề đã có bài nộp; lọc tag; bỏ `grading_mode`; sao chép tag khi copy đề |
| `app/modules/problems/importer.py` | [sửa] (4) Format JSON mới (`signature`, `tags`) |
| `app/modules/problems/deduplication.py` | [sửa] (4) Lấy tên hàm từ `signature` |
| `app/modules/testcases/service.py`, `testcase_import.py`, `testcase_format.py`, `schemas.py` | [sửa] (4) Chỉ testcase JSON, validate theo `signature`; (7) bỏ nhánh `stdin`/`stdout` |
| `app/modules/lessons/service.py`, `schemas.py` | [sửa] (4) Trả `signature`, `tags`, `starter_codes` sinh ra thay vì đọc cột |
| `app/modules/tags/__init__.py`, `service.py`, `schemas.py` | [mới] (4) Danh sách tag, chuyển slug ⇒ tag |
| `app/api/tags.py` | [mới] (4) `GET /tags` |
| `app/api/problems.py` | [sửa] (4) `POST /problems/signature/preview`; tham số `tag`, bỏ `grading_mode` |
| `app/api/router.py` | [sửa] (4) Đăng ký router `tags` |
| `tools/live_judge_check.py` | [sửa] (3) Chạy bộ đề kiểm thử cho 5 ngôn ngữ; (7) bỏ mẫu stdin |
| `tools/convert_problem_json.py` | [mới] (6) Đổi file JSON cũ sang format mới, kèm báo cáo |
| `tools/clear_problems.py` | [mới] (6) Xoá đề cũ (dry-run mặc định, `--yes` mới xoá) |
| `app/core/config.py` | [sửa] (3, nếu cần) Giới hạn thời gian/bộ nhớ cho Java sau khi đo |

### Test backend

| File | Thay đổi |
|---|---|
| `tests/unit/modules/submissions/signature/test_types.py`, `test_starter.py`, `test_drivers.py` | [mới] (2, 3) |
| `tests/unit/modules/tags/test_tag_service.py`, `tests/integration/api/test_tags.py` | [mới] (4) |
| `tests/support/fixtures/builders.py` | [sửa] (4) Builder đề dùng `signature`, tag |
| `tests/unit/modules/problems/*`, `tests/integration/api/test_problem_import.py`, `test_problem_bank_permissions.py`, `test_testcases.py`, `tests/unit/modules/testcases/*`, `tests/unit/modules/submissions/test_grading_chunks.py`, `test_judge0_run_submit.py` | [sửa] (4) Sang format mới, thêm ca tag và 409 |
| `tests/unit/modules/submissions/test_harness*.py` | [xoá] (7), thay bằng test của gói `signature` (các ca chống giả kết quả trong `test_harness_output_tampering.py` được chuyển sang) |

### Frontend

| File | Thay đổi |
|---|---|
| `src/lib/types/course.ts`, `src/lib/types/admin.ts` | [sửa] (5) `ProblemSignature`, `Tag`; bỏ field request cũ |
| `src/lib/api/endpoints/problems.ts`, `admin-management.ts`, `courses.ts`, `testcases.ts` | [sửa] (5) Gửi `signature`/`tags`, lọc `tag`, gọi preview chữ ký |
| `src/lib/api/endpoints/tags.ts`, `src/lib/hooks/use-tags.ts` | [mới] (5) `GET /tags` + hook React Query |
| `src/lib/hooks/use-problems.ts` | [sửa] (5) Hook preview chữ ký, tham số lọc tag |
| `src/components/shared/signature-editor.tsx` | [mới] (5) Form chữ ký + xem trước starter, dùng chung cho Admin và Teacher |
| `src/components/shared/tag-select.tsx`, `tag-badges.tsx` | [mới] (5) Chọn nhiều tag, hiện tag |
| `src/components/admin/admin-problem-editor.tsx`, `src/components/teacher/session-problem-editor.tsx` | [sửa] (5) Thay ô `function_name` + tab starter bằng `signature-editor`, thêm `tag-select` |
| `src/components/admin/admin-problem-testcases.tsx`, `src/components/teacher/session-edit-page.tsx` | [sửa] (5) Bỏ nhánh stdin, gợi ý kiểu tham số |
| `src/components/admin/admin-problem-bank.tsx`, `src/components/teacher/problem-bank-page.tsx`, `problem-bank-picker.tsx` | [sửa] (5) Lọc theo tag thay cho `grading_mode`, hiện tag |
| `src/components/admin/admin-bank-problem-detail.tsx`, `admin-problem-preview.tsx`, `src/components/teacher/teacher-bank-problem-detail.tsx` | [sửa] (5) Hiện chữ ký, tag, starter sinh ra |
| `src/components/shared/problem-import-dialog.tsx` | [sửa] (5) Format JSON mới |
| `src/components/student/code-editor.tsx`, student assignment page | [sửa] (5) Java có starter, chỉ hiện ngôn ngữ được hỗ trợ, hiện tag |
| `src/lib/helpers/languages.ts` | [sửa] (5) Bỏ ngoại lệ "Java chỉ chạy stdin" nếu có |
| `src/lib/i18n` | [sửa] (5) Chuỗi mới: form chữ ký, tên kiểu, tag, thông báo ngôn ngữ bị giới hạn |
| `src/test/mocks/handlers.ts`, các file `*.test.tsx` liên quan, `e2e/student/_support/world.ts` | [sửa] (5) Theo API mới |

### Docs

| File | Thay đổi |
|---|---|
| `docs/api-design-problem.md`, `api-design-testcase.md`, `use-cases-problem.md` | [sửa] (1) |
| `docs/samples/problem-import-v2.json` | [mới] (1) |
| `docs/diagrams/erd.puml` | [sửa] (4) Bảng `tag`, `problem_tag`, cột `signature` |
| `.claude/context/architecture.md` | [sửa] (4, 7) Mục pipeline chấm và mô hình dữ liệu |

## 11. Rủi ro

- **Suy kiểu sai khi đổi file JSON**: giảm thiểu bằng cách validate lại testcase và bằng báo cáo của script. Nếu đề có lời giải mẫu thì chạy lại lời giải trên Judge0 sau khi import.
- **Driver mới sai ở một kiểu hoặc ngôn ngữ nào đó**: bộ đề kiểm thử phủ mọi kiểu ở task 3 phải Accepted trên Judge0 thật trước khi làm task 4.
- **Tên trùng với driver**: driver dùng tiền tố `__cham`. Riêng Java, sinh viên không được đặt lớp tên `Main`; nếu có thì Judge0 báo lỗi biên dịch. Cần ghi điều này trong hướng dẫn cho sinh viên.
- **Java chậm**: xem mục 8.
