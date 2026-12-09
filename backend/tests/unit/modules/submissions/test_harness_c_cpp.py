"""Function harness C/C++: phân tích chữ ký từ starter code và sinh hàm ``main``.

Đây là phần dễ vỡ nhất của luồng chấm theo ``function_name``: chữ ký do giảng viên tự
viết (mảng, con trỏ, ``vector``, ``class Solution``, tham số độ dài mảng, ``returnSize``).
Test chia hai lớp:

- Phân tích tĩnh (luôn chạy): chữ ký được hiểu đúng, chữ ký không hỗ trợ bị từ chối
  bằng ``InvalidFormatError`` có thông báo rõ thay vì sinh code hỏng.
- Biên dịch và chạy thật (chỉ khi máy có ``gcc``/``g++``, CI Ubuntu có sẵn): code sinh
  ra biên dịch được và in đúng kết quả sau dấu mốc.
"""

import shutil
import subprocess

import pytest

from app.core.exceptions import InvalidFormatError
from app.modules.submissions.judge0 import harness

MARKER = harness.new_result_marker()


# ------------------------------------------------------------ _parse_cpp_signature
@pytest.mark.parametrize(
    "starter,name,expected",
    [
        (
            "int add(int a, int b) { return 0; }",
            "add",
            ("int", [("int", "a", False), ("int", "b", False)]),
        ),
        (
            "vector<int> twoSum(const vector<int>& nums, int target) {\n}",
            "twoSum",
            ("vector<int>", [("const vector<int>&", "nums", False), ("int", "target", False)]),
        ),
        (
            "class Solution {\npublic:\n    bool isOk(string s) { return true; }\n};",
            "isOk",
            ("bool", [("string", "s", False)]),
        ),
        (
            "int sum(int nums[], int numsSize) { return 0; }",
            "sum",
            ("int", [("int", "nums", True), ("int", "numsSize", False)]),
        ),
        (
            "// hàm phụ\nstatic inline long long f(int x = 5) { return x; }",
            "f",
            ("long long", [("int", "x", False)]),
        ),
        (
            "map<int, int> count(vector<pair<int, int>> edges) const {",
            "count",
            ("map<int, int>", [("vector<pair<int, int>>", "edges", False)]),
        ),
        ("int answer() { return 42; }", "answer", ("int", [])),
    ],
    ids=["scalars", "const-ref-vector", "class-method", "c-array", "default-and-qualifiers",
         "nested-templates", "no-params"],
)
def test_parse_cpp_signature(starter, name, expected):
    assert harness._parse_cpp_signature(starter, name) == expected


def test_parse_cpp_signature_returns_none_when_function_missing():
    assert harness._parse_cpp_signature("int other(int a) { return a; }", "add") is None


def test_parse_cpp_signature_rejects_unnamed_parameter():
    with pytest.raises(InvalidFormatError):
        harness._parse_cpp_signature("int add(int, int) { return 0; }", "add")


# -------------------------------------------------------------- _parse_c_signature
@pytest.mark.parametrize(
    "starter,name,expected",
    [
        ("int add(int a, int b) { return 0; }", "add", ("int", [("int", "a"), ("int", "b")])),
        (
            "int* twoSum(int* nums, int numsSize, int target, int* returnSize) {}",
            "twoSum",
            ("int*", [("int*", "nums"), ("int", "numsSize"), ("int", "target"),
                      ("int*", "returnSize")]),
        ),
        ("int sum(int nums[], int n) {}", "sum", ("int", [("int *", "nums"), ("int", "n")])),
        ("void reset(void) {}", "reset", ("void", [])),
        (
            "char *greet(const char *name) {}",
            "greet",
            ("char *", [("const char *", "name")]),
        ),
        (
            "/* tiện ích */\nstatic unsigned long long big(unsigned int x);",
            "big",
            ("unsigned long long", [("unsigned int", "x")]),
        ),
    ],
    ids=["scalars", "array-with-sizes", "array-brackets", "void-params", "strings",
         "comment-and-static"],
)
def test_parse_c_signature(starter, name, expected):
    assert harness._parse_c_signature(starter, name) == expected


@pytest.mark.parametrize(
    "starter",
    [
        "int other(int a) { return a; }",   # không có hàm cần chấm
        "int add(int a, ...) { return a; }",  # variadic
        "int add(int (*cb)(int)) { return 0; }",  # con trỏ hàm
    ],
    ids=["missing", "variadic", "function-pointer"],
)
def test_parse_c_signature_rejects_unsupported(starter):
    with pytest.raises(InvalidFormatError):
        harness._parse_c_signature(starter, "add")


# ------------------------------------------------------------------- _c_type_kind
@pytest.mark.parametrize(
    "type_name,kind",
    [
        ("int", "integer"),
        ("unsigned long long", "integer"),
        ("size_t", "integer"),
        ("uint32_t", "integer"),
        ("long double", "number"),
        ("const int", "integer"),
        ("double", "number"),
        ("float", "number"),
        ("bool", "bool"),
        ("_Bool", "bool"),
        ("char", "char"),
        ("char *", "string"),
        ("const char*", "string"),
        ("char **", "string_array"),
        ("int *", "array"),
        ("double*", "array"),
    ],
)
def test_c_type_kind(type_name, kind):
    assert harness._c_type_kind(type_name) == kind


@pytest.mark.parametrize(
    "type_name",
    [
        # So theo từ, không theo chuỗi con: "Point" chứa "int", "Character" chứa "char".
        "struct Point",
        "struct Character",
        "struct Point *",
        "enum Color",
        "Interval",
        "struct Node",
        "Node",
        "void",
    ],
)
def test_c_type_kind_rejects_unknown_types(type_name):
    with pytest.raises(InvalidFormatError):
        harness._c_type_kind(type_name)


# --------------------------------------------------------- build_c_function_source
def _c_main(starter: str, name: str) -> str:
    source = harness.build_c_function_source(starter, name, starter, MARKER)
    return source[source.index("int main(void)"):]


def test_c_array_size_parameter_is_filled_from_json_array_length():
    main = _c_main("int sum(int* nums, int numsSize) { return 0; }", "sum")

    # numsSize không chiếm slot JSON: input chỉ có đúng 1 phần tử là mảng.
    assert "int numsSize = __cham_input->a[0]->n;" in main
    assert "sum(__arg_0, numsSize)" in main
    assert "__cham_input->n > 1" in main
    assert "__cham_input->a[0]->type != 4" in main


def test_c_array_return_uses_trailing_return_size():
    main = _c_main(
        "int* twoSum(int* nums, int numsSize, int target, int* returnSize) { return 0; }",
        "twoSum",
    )

    assert "int returnSize = 0;" in main
    assert "twoSum(__arg_0, numsSize, __arg_2, &returnSize)" in main
    assert "__i<returnSize" in main
    assert "__cham_input->n > 2" in main


@pytest.mark.parametrize(
    "starter,name",
    [
        ("", "add"),                                                  # thiếu starter C
        ("int main(void) { return 0; }", "main"),                     # trùng hàm main
        ("int* f(int* nums, int numsSize) { return 0; }", "f"),       # trả mảng thiếu returnSize
        ("int f(int** grid, int gridSize) { return 0; }", "f"),       # con trỏ nhiều cấp
        ("char** f(int n, int* returnSize) { return 0; }", "f"),     # trả mảng chuỗi
        ("int f(struct Point p) { return 0; }", "f"),                 # kiểu struct
        ("int f(long double* xs, int xsSize) { return 0; }", "f"),    # mảng kiểu lạ
    ],
    ids=["empty-starter", "main", "array-return-without-size", "double-pointer",
         "string-array-return", "struct-param", "unsupported-array-type"],
)
def test_c_unsupported_signatures_are_rejected(starter, name):
    with pytest.raises(InvalidFormatError):
        harness.build_c_function_source(starter, name, starter, MARKER)


# ------------------------------------------------------- build_cpp_function_source
def _cpp_main(starter: str, name: str) -> str:
    source = harness.build_cpp_function_source(starter, name, starter, MARKER)
    return source[source.rindex("int main()"):]


def test_cpp_class_method_is_called_on_a_solution_object():
    main = _cpp_main(
        "class Solution {\npublic:\n    int add(int a, int b) { return a + b; }\n};", "add"
    )

    assert "Solution solution;" in main
    assert "__cham::call_method(&Solution::add, solution, root.array)" in main


def test_cpp_free_function_uses_generic_caller():
    main = _cpp_main("vector<int> twoSum(vector<int>& nums, int target) { return {}; }", "twoSum")

    assert "__cham::call_global(&twoSum, root.array)" in main


def test_cpp_size_parameters_are_hidden_from_json_input():
    main = _cpp_main(
        "int* twoSum(int* nums, int numsSize, int target, int* returnSize) { return nullptr; }",
        "twoSum",
    )

    # Chỉ nums và target lấy từ JSON; numsSize, returnSize do harness tự điền.
    assert "root.array.size() != 2" in main
    assert "static_cast<int>(root.array[0].array.size())" in main
    assert "int __cham_return_size = 0;" in main
    assert "twoSum(__cham_arg_0, __cham_arg_1, __cham_arg_2, __cham_arg_3)" in main


@pytest.mark.parametrize(
    "starter,name",
    [
        ("", "add"),
        ("int main() { return 0; }", "main"),
        ("int* f(int* nums, int numsSize) { return nullptr; }", "f"),
        ("int* f(int* returnSize, int* nums, int numsSize) { return nullptr; }", "f"),
        ("int** f(int* nums, int numsSize, int* returnSize) { return nullptr; }", "f"),
        ("int f(int* nums, int numsSize, int* returnSize) { return 0; }", "f"),
        ("int* f(int* nums, double numsSize, int* returnSize) { return nullptr; }", "f"),
        ("int other(int a) { return a; }", "add"),
    ],
    ids=["empty-starter", "main", "pointer-return-without-size", "return-size-not-last",
         "double-pointer-return", "return-size-without-pointer-return",
         "non-integer-size", "function-missing"],
)
def test_cpp_unsupported_signatures_are_rejected(starter, name):
    with pytest.raises(InvalidFormatError):
        harness.build_cpp_function_source(starter, name, starter, MARKER)


# ------------------------------------------------------------ validate_starter_codes
PY_ADD = "def add(a, b):\n    pass\n"
JS_ADD = "function add(a, b) {\n}\n"


def test_valid_function_mode_starters_pass():
    starters = {
        "python": PY_ADD,
        "javascript": JS_ADD,
        "c": "int add(int a, int b) { return 0; }",
        "cpp": "class Solution {\npublic:\n    int add(int a, int b) { return 0; }\n};",
    }

    harness.validate_starter_codes("add", starters)


def test_stdin_mode_drops_blank_starters():
    starters = {"python": "  ", "cpp": "int main() {}", "java": ""}

    harness.validate_starter_codes(None, starters)

    assert starters == {"cpp": "int main() {}"}


@pytest.mark.parametrize(
    "starters,message",
    [
        ({"python": PY_ADD, "javascript": JS_ADD, "ruby": "def add; end"}, "chỉ nhận"),
        ({"python": PY_ADD, "javascript": 1}, "chỉ nhận"),
        ({"python": PY_ADD, "javascript": "  "}, "không được để trống"),
        ({"python": PY_ADD, "javascript": JS_ADD, "java": "class Main {}"}, "Java"),
        ({"python": PY_ADD}, "javascript"),
        ({"python": "def other():\n    pass\n", "javascript": JS_ADD}, "starter_codes.python"),
        (
            {"python": PY_ADD, "javascript": JS_ADD,
             "cpp": "int* add(int* nums, int numsSize) { return nullptr; }"},
            "starter_codes.cpp không dùng được với harness",
        ),
        (
            {"python": PY_ADD, "javascript": JS_ADD, "c": "int add(struct P p) { return 0; }"},
            "starter_codes.c không dùng được với harness",
        ),
    ],
    ids=["unknown-language", "non-string", "blank", "java", "missing-required",
         "required-without-function", "broken-cpp", "broken-c"],
)
def test_invalid_function_mode_starters_are_rejected(starters, message):
    with pytest.raises(InvalidFormatError) as error:
        harness.validate_starter_codes("add", starters)
    assert message in error.value.message


# -------------------------------------------------- biên dịch và chạy thật (gcc/g++)
def _compile_and_run(
    compiler: list[str], suffix: str, source: str, stdin: str, tmp_path, libs: tuple = ()
) -> str:
    """Biên dịch giống Judge0: ``gcc main.c -lm``; C++ thêm ``-std=c++17`` như config.LANGUAGES."""
    path = tmp_path / f"main{suffix}"
    binary = tmp_path / "main.out"
    path.write_text(source, encoding="utf-8")
    subprocess.run([*compiler, str(path), "-o", str(binary), *libs], check=True,
                   capture_output=True, timeout=120)
    return subprocess.run([str(binary)], input=stdin, capture_output=True, text=True,
                          timeout=10).stdout


C_CASES = [
    (
        "int add(int a, int b) { printf(\"debug\\n\"); return a + b; }",
        "add", "[2,3]", "5",
    ),
    (
        "int* twoSum(int* nums, int numsSize, int target, int* returnSize) {\n"
        "  int *r = malloc(2 * sizeof(int)); *returnSize = 0;\n"
        "  for (int i = 0; i < numsSize; ++i) for (int j = i + 1; j < numsSize; ++j)\n"
        "    if (nums[i] + nums[j] == target) { r[0] = i; r[1] = j; *returnSize = 2; return r; }\n"
        "  return r;\n}",
        "twoSum", "[[2,7,11,15],9]", "[0,1]",
    ),
    (
        "double avg(double* xs, int xsSize) { double s = 0; for (int i = 0; i < xsSize; ++i) "
        "s += xs[i]; return xsSize ? s / xsSize : 0; }",
        "avg", "[[1.5,2.5]]", "2.0",
    ),
    (
        "char *shout(char *s) { for (char *p = s; *p; ++p) *p = toupper((unsigned char)*p); "
        "return s; }",
        "shout", '["hi"]', '"HI"',
    ),
    (
        "_Bool isEven(int n) { return n % 2 == 0; }",
        "isEven", "[4]", "true",
    ),
]

CPP_CASES = [
    (
        "class Solution {\npublic:\n  vector<int> twoSum(vector<int>& nums, int target) {\n"
        "    cout << \"debug\" << endl;\n"
        "    for (int i = 0; i < (int)nums.size(); ++i)\n"
        "      for (int j = i + 1; j < (int)nums.size(); ++j)\n"
        "        if (nums[i] + nums[j] == target) return {i, j};\n"
        "    return {};\n  }\n};",
        "twoSum", "[[2,7,11,15],9]", "[0,1]",
    ),
    (
        "string join(const vector<string>& words, char sep) { string r;\n"
        "  for (size_t i = 0; i < words.size(); ++i) { if (i) r += sep; r += words[i]; }\n"
        "  return r; }",
        "join", '[["a","b"],"-"]', '"a-b"',
    ),
    (
        "int* twice(int* nums, int numsSize, int* returnSize) {\n"
        "  int *r = new int[numsSize]; for (int i = 0; i < numsSize; ++i) r[i] = 2 * nums[i];\n"
        "  *returnSize = numsSize; return r; }",
        "twice", "[[1,2,3]]", "[2,4,6]",
    ),
]


@pytest.mark.skipif(shutil.which("gcc") is None, reason="máy không có gcc")
@pytest.mark.parametrize("code,name,stdin,expected", C_CASES,
                         ids=["scalars", "two-sum", "double-array", "string", "bool"])
def test_c_harness_compiles_and_returns_result(tmp_path, code, name, stdin, expected):
    source = harness.build_c_function_source(code, name, code, MARKER)
    stdout = _compile_and_run(["gcc"], ".c", source, stdin, tmp_path, ["-lm"])

    assert harness.json_outputs_match(expected, harness.extract_result(stdout, MARKER))


@pytest.mark.skipif(shutil.which("g++") is None, reason="máy không có g++")
@pytest.mark.parametrize("code,name,stdin,expected", CPP_CASES,
                         ids=["class-vector", "strings-and-char", "pointer-with-sizes"])
def test_cpp_harness_compiles_and_returns_result(tmp_path, code, name, stdin, expected):
    source = harness.build_cpp_function_source(code, name, code, MARKER)
    stdout = _compile_and_run(["g++", "-std=c++17"], ".cpp", source, stdin, tmp_path)

    assert harness.json_outputs_match(expected, harness.extract_result(stdout, MARKER))
