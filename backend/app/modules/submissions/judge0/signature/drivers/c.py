"""Driver C: runtime JSON + hàm của sinh viên + main sinh theo chữ ký (quy ước LeetCode).

Mảng truyền kèm độ dài: ``int* nums, int numsSize``; mảng 2 chiều thêm ``int* xColSize``.
Hàm trả mảng nhận ``int* returnSize`` (và ``int** returnColumnSizes`` nếu 2 chiều).
"""
import json

from app.modules.submissions.judge0.signature.drivers._common import (
    C_PROCESS_RUNTIME,
    c_case_loop,
    cpu_limit_seconds,
)
from app.modules.submissions.judge0.signature.starter import c_type
from app.modules.submissions.judge0.signature.types import Signature, TypeSpec

# Mọi tên của runtime có tiền tố __cham để không đụng tên hàm/biến của sinh viên. Không
# gọi hàm của libm (sqrt, isnan...) vì Judge0 không link -lm cho C.
_RUNTIME = r'''#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdbool.h>
#include <stdint.h>
#include <limits.h>
#include <float.h>
#include <ctype.h>
#include <math.h>

typedef struct __cham_json {
  int kind; /* 0 null, 1 bool, 2 number, 3 string, 4 array, 5 object */
  bool boolean;
  long long integer;
  double number;
  char *text;
  struct __cham_json **items;
  int count;
} __cham_json;

static const char *__cham_cur;

static void __cham_fail(const char *message) {
  fflush(stdout);
  fprintf(stderr, "Dữ liệu testcase không hợp lệ: %s\n", message);
  exit(3);
}

static void *__cham_alloc(size_t size) {
  void *memory = calloc(size ? size : 1, 1);
  if (!memory) __cham_fail("hết bộ nhớ");
  return memory;
}

static void __cham_ws(void) {
  while (*__cham_cur == ' ' || *__cham_cur == '\n' || *__cham_cur == '\r' || *__cham_cur == '\t') ++__cham_cur;
}

static unsigned __cham_hex4(void) {
  unsigned value = 0;
  for (int i = 0; i < 4; ++i) {
    char h = *__cham_cur++;
    value <<= 4;
    if (h >= '0' && h <= '9') value |= (unsigned)(h - '0');
    else if (h >= 'a' && h <= 'f') value |= (unsigned)(h - 'a' + 10);
    else if (h >= 'A' && h <= 'F') value |= (unsigned)(h - 'A' + 10);
    else __cham_fail("\\u sai");
  }
  return value;
}

static void __cham_utf8(char *out, size_t *n, unsigned cp) {
  if (cp < 0x80) out[(*n)++] = (char)cp;
  else if (cp < 0x800) { out[(*n)++] = (char)(0xC0 | (cp >> 6)); out[(*n)++] = (char)(0x80 | (cp & 63)); }
  else if (cp < 0x10000) { out[(*n)++] = (char)(0xE0 | (cp >> 12)); out[(*n)++] = (char)(0x80 | ((cp >> 6) & 63)); out[(*n)++] = (char)(0x80 | (cp & 63)); }
  else { out[(*n)++] = (char)(0xF0 | (cp >> 18)); out[(*n)++] = (char)(0x80 | ((cp >> 12) & 63)); out[(*n)++] = (char)(0x80 | ((cp >> 6) & 63)); out[(*n)++] = (char)(0x80 | (cp & 63)); }
}

static char *__cham_parse_string(void) {
  ++__cham_cur; /* bỏ dấu " mở */
  /* Chuỗi đã giải mã không dài hơn chuỗi JSON gốc. Chỉ xin đủ tới dấu " đóng: xin theo cả phần
     input còn lại thì mảng vài nghìn chuỗi đã vượt giới hạn bộ nhớ. */
  size_t raw = 0;
  while (__cham_cur[raw] && __cham_cur[raw] != '"') {
    if (__cham_cur[raw] == '\\' && __cham_cur[raw + 1]) ++raw;
    ++raw;
  }
  char *out = (char *)__cham_alloc(raw + 1);
  size_t n = 0;
  while (*__cham_cur != '"') {
    if (!*__cham_cur) __cham_fail("chuỗi chưa đóng");
    if (*__cham_cur != '\\') { out[n++] = *__cham_cur++; continue; }
    ++__cham_cur;
    char e = *__cham_cur++;
    if (e == 'u') {
      unsigned cp = __cham_hex4();
      if (cp >= 0xD800 && cp <= 0xDBFF && __cham_cur[0] == '\\' && __cham_cur[1] == 'u') {
        __cham_cur += 2;
        unsigned low = __cham_hex4();
        if (low >= 0xDC00 && low <= 0xDFFF) cp = 0x10000 + ((cp - 0xD800) << 10) + (low - 0xDC00);
      }
      __cham_utf8(out, &n, cp);
    } else if (e == 'n') out[n++] = '\n';
    else if (e == 'r') out[n++] = '\r';
    else if (e == 't') out[n++] = '\t';
    else if (e == 'b') out[n++] = '\b';
    else if (e == 'f') out[n++] = '\f';
    else if (e == '"' || e == '\\' || e == '/') out[n++] = e;
    else __cham_fail("escape sai");
  }
  ++__cham_cur;
  out[n] = 0;
  return out;
}

static __cham_json *__cham_parse(void) {
  __cham_ws();
  __cham_json *value = (__cham_json *)__cham_alloc(sizeof(__cham_json));
  char c = *__cham_cur;
  if (c == '"') { value->kind = 3; value->text = __cham_parse_string(); return value; }
  if (c == '[' || c == '{') {
    char close = c == '[' ? ']' : '}';
    value->kind = c == '[' ? 4 : 5;
    ++__cham_cur;
    __cham_ws();
    if (*__cham_cur == close) { ++__cham_cur; return value; }
    int capacity = 4;
    value->items = (__cham_json **)__cham_alloc(sizeof(__cham_json *) * capacity);
    while (1) {
      if (value->kind == 5) {
        __cham_ws();
        if (*__cham_cur != '"') __cham_fail("object sai");
        __cham_parse_string();
        __cham_ws();
        if (*__cham_cur++ != ':') __cham_fail("object sai");
      }
      if (value->count == capacity) {
        capacity *= 2;
        value->items = (__cham_json **)realloc(value->items, sizeof(__cham_json *) * capacity);
        if (!value->items) __cham_fail("hết bộ nhớ");
      }
      value->items[value->count++] = __cham_parse();
      __cham_ws();
      char separator = *__cham_cur++;
      if (separator == close) return value;
      if (separator != ',') __cham_fail("mảng sai");
    }
  }
  if (strncmp(__cham_cur, "true", 4) == 0) { __cham_cur += 4; value->kind = 1; value->boolean = true; return value; }
  if (strncmp(__cham_cur, "false", 5) == 0) { __cham_cur += 5; value->kind = 1; return value; }
  if (strncmp(__cham_cur, "null", 4) == 0) { __cham_cur += 4; return value; }
  const char *start = __cham_cur;
  bool integral = true;
  if (*__cham_cur == '-') ++__cham_cur;
  while ((*__cham_cur >= '0' && *__cham_cur <= '9') || *__cham_cur == '.' || *__cham_cur == 'e' || *__cham_cur == 'E' || *__cham_cur == '+' || *__cham_cur == '-') {
    if (*__cham_cur == '.' || *__cham_cur == 'e' || *__cham_cur == 'E') integral = false;
    ++__cham_cur;
  }
  if (__cham_cur == start || (__cham_cur == start + 1 && *start == '-')) __cham_fail("giá trị sai");
  value->kind = 2;
  value->number = strtod(start, NULL);
  value->integer = integral ? strtoll(start, NULL, 10) : (long long)value->number;
  return value;
}

static __cham_json *__cham_array(__cham_json *value) {
  if (value->kind != 4) __cham_fail("cần mảng");
  return value;
}
static long long __cham_int(__cham_json *value) {
  if (value->kind != 2) __cham_fail("cần số nguyên");
  return value->integer;
}
static double __cham_double(__cham_json *value) {
  if (value->kind != 2) __cham_fail("cần số");
  return value->number;
}
static bool __cham_bool(__cham_json *value) {
  if (value->kind != 1) __cham_fail("cần bool");
  return value->boolean;
}
static char __cham_char(__cham_json *value) {
  if (value->kind != 3 || strlen(value->text) != 1) __cham_fail("cần char");
  return value->text[0];
}
static char *__cham_string(__cham_json *value) {
  if (value->kind != 3) __cham_fail("cần string");
  char *copy = (char *)__cham_alloc(strlen(value->text) + 1);
  strcpy(copy, value->text);
  return copy;
}

static void __cham_print_string(const char *text) {
  static const char *hex = "0123456789abcdef";
  if (!text) { fputs("null", stdout); return; }
  putchar('"');
  for (; *text; ++text) {
    unsigned char c = (unsigned char)*text;
    if (c == '"' || c == '\\') { putchar('\\'); putchar(c); }
    else if (c == '\n') fputs("\\n", stdout);
    else if (c == '\r') fputs("\\r", stdout);
    else if (c == '\t') fputs("\\t", stdout);
    else if (c == '\b') fputs("\\b", stdout);
    else if (c == '\f') fputs("\\f", stdout);
    else if (c < 0x20) { fputs("\\u00", stdout); putchar(hex[c >> 4]); putchar(hex[c & 15]); }
    else putchar(c);
  }
  putchar('"');
}
static void __cham_print_char(char c) {
  char text[2] = {c, 0};
  __cham_print_string(text);
}
static void __cham_print_double(double value) {
  if (value != value || value > DBL_MAX || value < -DBL_MAX) fputs("null", stdout);
  else printf("%.17g", value);
}
static void __cham_print_bool(bool value) { fputs(value ? "true" : "false", stdout); }
static void __cham_check_array(const void *array, int size, const char *what) {
  if (size < 0) { fflush(stdout); fprintf(stderr, "%s không được âm\n", what); exit(1); }
  if (!array && size > 0) { fflush(stdout); fprintf(stderr, "Hàm trả về NULL nhưng %s > 0\n", what); exit(1); }
}
static void __cham_begin(const char *marker, int index, double seconds) {
  fflush(stdout);
  printf("%s%d:%.6f:", marker, index, seconds);
}
'''

_SCALAR_READ = {
    "int": "(int)__cham_int({node})",
    "long": "__cham_int({node})",
    "double": "__cham_double({node})",
    "bool": "__cham_bool({node})",
    "char": "__cham_char({node})",
    "string": "__cham_string({node})",
}
_SCALAR_PRINT = {
    "int": 'printf("%d", (int)({value}));',
    "long": 'printf("%lld", (long long)({value}));',
    "double": "__cham_print_double({value});",
    "bool": "__cham_print_bool({value});",
    "char": "__cham_print_char({value});",
    "string": "__cham_print_string({value});",
}


def _decode(variable: str, node: str, type_spec: TypeSpec) -> tuple[list[str], list[str]]:
    """(câu lệnh C khai báo biến, các đối số truyền vào hàm) cho một tham số."""
    element = c_type(TypeSpec(type_spec.base))
    read = _SCALAR_READ[type_spec.base]
    if type_spec.dims == 0:
        return [f"{c_type(type_spec)} {variable} = {read.format(node=node)};"], [variable]
    size = f"{variable}Size"
    if type_spec.dims == 1:
        lines = [
            f"__cham_json *{variable}_node = __cham_array({node});",
            f"int {size} = {variable}_node->count;",
            # +1 phần tử (calloc = 0) để mảng char luôn có NUL ở cuối.
            f"{element} *{variable} = ({element} *)__cham_alloc(sizeof({element}) * ({size} + 1));",
            f"for (int __i = 0; __i < {size}; ++__i) "
            f"{variable}[__i] = {read.format(node=f'{variable}_node->items[__i]')};",
        ]
        return lines, [variable, size]
    cols = f"{variable}ColSize"
    lines = [
        f"__cham_json *{variable}_node = __cham_array({node});",
        f"int {size} = {variable}_node->count;",
        f"{element} **{variable} = ({element} **)__cham_alloc(sizeof({element} *) * ({size} + 1));",
        f"int *{cols} = (int *)__cham_alloc(sizeof(int) * ({size} + 1));",
        f"for (int __i = 0; __i < {size}; ++__i) {{",
        f"  __cham_json *__row = __cham_array({variable}_node->items[__i]);",
        f"  {cols}[__i] = __row->count;",
        f"  {variable}[__i] = ({element} *)__cham_alloc(sizeof({element}) * (__row->count + 1));",
        f"  for (int __j = 0; __j < __row->count; ++__j) "
        f"{variable}[__i][__j] = {read.format(node='__row->items[__j]')};",
        "}",
    ]
    return lines, [variable, size, cols]


def _print(value: str, type_spec: TypeSpec, size: str | None = None, cols: str | None = None) -> list[str]:
    scalar = _SCALAR_PRINT[type_spec.base]
    if type_spec.dims == 0:
        return [scalar.format(value=value)]
    if type_spec.dims == 1:
        return [
            "putchar('[');",
            f"for (int __i = 0; __i < {size}; ++__i) {{ if (__i) putchar(','); "
            + scalar.format(value=f"{value}[__i]") + " }",
            "putchar(']');",
        ]
    return [
        "putchar('[');",
        f"for (int __i = 0; __i < {size}; ++__i) {{",
        "  if (__i) putchar(',');",
        f'  __cham_check_array({value}[__i], {cols}[__i], "returnColumnSizes[i]");',
        "  putchar('[');",
        f"  for (int __j = 0; __j < {cols}[__i]; ++__j) {{ if (__j) putchar(','); "
        + scalar.format(value=f"{value}[__i][__j]") + " }",
        "  putchar(']');",
        "}",
        "putchar(']');",
    ]


def build_c_source(
    signature: Signature, student_code: str, marker: str, case_cpu_seconds: float | None = None,
) -> str:
    lines: list[str] = []
    arguments: list[str] = []
    decoded: list[list[str]] = []
    for index, param in enumerate(signature.params):
        statements, args = _decode(f"__cham_a{index}", f"__cham_case->items[{index}]", param.type)
        lines += statements
        arguments += args
        decoded.append(args)
    return_type = signature.return_type
    marker_literal = json.dumps(marker)  # chuỗi JSON chỉ có ASCII cũng là literal C hợp lệ
    if return_type is not None and return_type.dims >= 1:
        arguments.append("&__cham_return_size")
        lines.append("int __cham_return_size = 0;")
        if return_type.dims == 2:
            arguments.append("&__cham_return_cols")
            lines.append("int *__cham_return_cols = NULL;")
    call = f"{signature.function_name}({', '.join(arguments)})"
    begin = f"__cham_begin({marker_literal}, __cham_index, __cham_seconds);"
    lines.append("long __cham_start = __cham_sys_clock();")
    lines.append("__cham_mute();")
    if return_type is None:
        lines.append(f"{call};")
        lines += _stop_clock()
        lines.append(begin)
        if signature.params:
            # Hàm void sửa tại chỗ: kết quả là tham số đầu tiên sau khi gọi (như LeetCode).
            first = decoded[0]
            lines += _print(first[0], signature.params[0].type, *first[1:])
        else:
            lines.append('fputs("null", stdout);')
    else:
        lines.append(f"{c_type(return_type)} __cham_result = {call};")
        lines += _stop_clock()
        if return_type.dims >= 1:
            lines.append('__cham_check_array(__cham_result, __cham_return_size, "returnSize");')
        if return_type.dims == 2:
            lines.append(
                '__cham_check_array(__cham_return_cols, __cham_return_size, "returnSize");'
            )
        lines.append(begin)
        lines += _print("__cham_result", return_type, "__cham_return_size", "__cham_return_cols")
    lines.append("fflush(stdout);")
    body = "\n  ".join(lines)
    run_case = (
        "static void __cham_run_case(__cham_json *__cham_case, int __cham_index) {\n"
        f"  if (__cham_case->kind != 4 || __cham_case->count != {len(signature.params)}) "
        "__cham_fail(\"sai số đối số\");\n"
        f"  {body}\n"
        "}\n"
    )
    main = (
        "int main(void) {\n"
        "  size_t __cham_cap = 1 << 16, __cham_len = 0;\n"
        "  char *__cham_input = (char *)__cham_alloc(__cham_cap);\n"
        "  size_t __cham_read;\n"
        "  while ((__cham_read = fread(__cham_input + __cham_len, 1, __cham_cap - __cham_len - 1, stdin)) > 0) {\n"
        "    __cham_len += __cham_read;\n"
        "    if (__cham_len + 1 >= __cham_cap) {\n"
        "      __cham_cap *= 2;\n"
        "      __cham_input = (char *)realloc(__cham_input, __cham_cap);\n"
        "      if (!__cham_input) __cham_fail(\"hết bộ nhớ\");\n"
        "    }\n"
        "  }\n"
        "  __cham_input[__cham_len] = 0;\n"
        "  __cham_cur = __cham_input;\n"
        "  __cham_json *__cham_cases = __cham_parse();\n"
        "  if (__cham_cases->kind != 4) __cham_fail(\"cần danh sách testcase\");\n"
        + c_case_loop(
            marker_literal, cpu_limit_seconds(case_cpu_seconds), "__cham_run_case",
            "__cham_cases->count", "__cham_cases->items[__cham_index]",
        )
        + "  fflush(stdout);\n"
        "  return 0;\n"
        "}\n"
    )
    # #line giữ số dòng lỗi biên dịch khớp code sinh viên.
    return (
        f"{_RUNTIME}"
        f"{C_PROCESS_RUNTIME.format(extern='extern')}"
        '#line 1 "solution.c"\n'
        f"{student_code}\n"
        '#line 1 "cham_driver.c"\n'
        f"{run_case}"
        f"{main}"
    )


def _stop_clock() -> list[str]:
    return [
        "__cham_unmute();",
        "double __cham_seconds = (__cham_sys_clock() - __cham_start) / __CHAM_CLOCKS_PER_SEC;",
    ]
