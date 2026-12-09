"""Driver C++: runtime JSON + code sinh viên (class Solution) + main sinh theo chữ ký."""
import json

from app.modules.submissions.judge0.signature.drivers._common import (
    C_PROCESS_RUNTIME,
    c_case_loop,
    cpu_limit_seconds,
)
from app.modules.submissions.judge0.signature.starter import cpp_type
from app.modules.submissions.judge0.signature.types import Signature

# Judge0 biên dịch bằng GCC 14 (id 203), cờ trong config.LANGUAGES. Runtime chỉ dùng C++17
# để vẫn biên dịch được bằng GCC 9 của Judge0 gốc (id 54).
_RUNTIME = r'''#include <bits/stdc++.h>
using namespace std;
namespace __cham {
struct J {
  enum Kind { Null, Bool, Number, String, Array, Object } kind = Null;
  bool boolean = false;
  bool integral = false;
  long long integer = 0;
  double number = 0;
  string text;
  vector<J> items;
};
[[noreturn]] inline void fail(const string& message) {
  fflush(stdout);
  cerr << "Dữ liệu testcase không hợp lệ: " << message << endl;
  exit(3);
}
struct Parser {
  const string& s; size_t pos = 0;
  explicit Parser(const string& source) : s(source) {}
  void ws() { while (pos < s.size() && (s[pos] == ' ' || s[pos] == '\n' || s[pos] == '\r' || s[pos] == '\t')) ++pos; }
  char peek() { ws(); return pos < s.size() ? s[pos] : '\0'; }
  void expect(char c) { if (peek() != c) fail(string("cần '") + c + "'"); ++pos; }
  unsigned hex4() {
    if (pos + 4 > s.size()) fail("\\u thiếu chữ số");
    unsigned cp = 0;
    for (int i = 0; i < 4; ++i) {
      char h = s[pos++]; cp <<= 4;
      if (h >= '0' && h <= '9') cp |= h - '0';
      else if (h >= 'a' && h <= 'f') cp |= h - 'a' + 10;
      else if (h >= 'A' && h <= 'F') cp |= h - 'A' + 10;
      else fail("\\u sai");
    }
    return cp;
  }
  static void utf8(string& out, unsigned cp) {
    if (cp < 0x80) out += char(cp);
    else if (cp < 0x800) { out += char(0xC0 | (cp >> 6)); out += char(0x80 | (cp & 63)); }
    else if (cp < 0x10000) { out += char(0xE0 | (cp >> 12)); out += char(0x80 | ((cp >> 6) & 63)); out += char(0x80 | (cp & 63)); }
    else { out += char(0xF0 | (cp >> 18)); out += char(0x80 | ((cp >> 12) & 63)); out += char(0x80 | ((cp >> 6) & 63)); out += char(0x80 | (cp & 63)); }
  }
  string str() {
    expect('"');
    string out;
    while (true) {
      if (pos >= s.size()) fail("chuỗi chưa đóng");
      char c = s[pos++];
      if (c == '"') return out;
      if (c != '\\') { out += c; continue; }
      if (pos >= s.size()) fail("escape sai");
      char e = s[pos++];
      switch (e) {
        case '"': out += '"'; break; case '\\': out += '\\'; break; case '/': out += '/'; break;
        case 'b': out += '\b'; break; case 'f': out += '\f'; break; case 'n': out += '\n'; break;
        case 'r': out += '\r'; break; case 't': out += '\t'; break;
        case 'u': {
          unsigned cp = hex4();
          if (cp >= 0xD800 && cp <= 0xDBFF && pos + 6 <= s.size() && s[pos] == '\\' && s[pos + 1] == 'u') {
            pos += 2; unsigned low = hex4();
            if (low >= 0xDC00 && low <= 0xDFFF) cp = 0x10000 + ((cp - 0xD800) << 10) + (low - 0xDC00);
          }
          utf8(out, cp); break;
        }
        default: fail("escape sai");
      }
    }
  }
  J value() {
    J out; char c = peek();
    if (c == '"') { out.kind = J::String; out.text = str(); return out; }
    if (c == '[') {
      ++pos; out.kind = J::Array;
      if (peek() == ']') { ++pos; return out; }
      while (true) {
        out.items.push_back(value());
        char sep = peek(); ++pos;
        if (sep == ']') return out;
        if (sep != ',') fail("mảng sai");
      }
    }
    if (c == '{') {
      ++pos; out.kind = J::Object;
      if (peek() == '}') { ++pos; return out; }
      while (true) {
        str(); expect(':'); value();
        char sep = peek(); ++pos;
        if (sep == '}') return out;
        if (sep != ',') fail("object sai");
      }
    }
    if (s.compare(pos, 4, "true") == 0) { pos += 4; out.kind = J::Bool; out.boolean = true; return out; }
    if (s.compare(pos, 5, "false") == 0) { pos += 5; out.kind = J::Bool; return out; }
    if (s.compare(pos, 4, "null") == 0) { pos += 4; return out; }
    size_t start = pos;
    if (pos < s.size() && s[pos] == '-') ++pos;
    while (pos < s.size() && (isdigit((unsigned char)s[pos]) || s[pos] == '.' || s[pos] == 'e' || s[pos] == 'E' || s[pos] == '+' || s[pos] == '-')) ++pos;
    string token = s.substr(start, pos - start);
    if (token.empty() || token == "-") fail("giá trị sai");
    bool integral = token.find_first_of(".eE") == string::npos;
    out.kind = J::Number; out.integral = integral;
    out.number = strtod(token.c_str(), nullptr);
    out.integer = integral ? strtoll(token.c_str(), nullptr, 10) : (long long)out.number;
    return out;
  }
};
template<class T> struct is_vector : false_type {};
template<class T, class A> struct is_vector<vector<T, A>> : true_type {};
template<class T> T from(const J& j) {
  if constexpr (is_same_v<T, bool>) { if (j.kind != J::Bool) fail("cần bool"); return j.boolean; }
  else if constexpr (is_same_v<T, char>) { if (j.kind != J::String || j.text.size() != 1) fail("cần char"); return j.text[0]; }
  else if constexpr (is_same_v<T, string>) { if (j.kind != J::String) fail("cần string"); return j.text; }
  else if constexpr (is_same_v<T, double>) { if (j.kind != J::Number) fail("cần số"); return j.number; }
  else if constexpr (is_integral_v<T>) { if (j.kind != J::Number) fail("cần số nguyên"); return static_cast<T>(j.integer); }
  else if constexpr (is_vector<T>::value) {
    if (j.kind != J::Array) fail("cần mảng");
    T out; out.reserve(j.items.size());
    for (const auto& item : j.items) out.push_back(from<typename T::value_type>(item));
    return out;
  } else static_assert(sizeof(T) == 0, "kiểu chưa hỗ trợ");
}
inline string quote(const string& s) {
  static const char* hex = "0123456789abcdef";
  string out = "\"";
  for (unsigned char c : s) {
    if (c == '"' || c == '\\') { out += '\\'; out += char(c); }
    else if (c == '\n') out += "\\n"; else if (c == '\r') out += "\\r"; else if (c == '\t') out += "\\t";
    else if (c == '\b') out += "\\b"; else if (c == '\f') out += "\\f";
    else if (c < 0x20) { out += "\\u00"; out += hex[c >> 4]; out += hex[c & 15]; }
    else out += char(c);
  }
  return out + "\"";
}
template<class T> string to(const T& v) {
  if constexpr (is_same_v<T, bool>) return v ? "true" : "false";
  else if constexpr (is_same_v<T, char>) return quote(string(1, v));
  else if constexpr (is_same_v<T, string>) return quote(v);
  else if constexpr (is_floating_point_v<T>) {
    if (!isfinite(v)) return "null";
    char buffer[64]; snprintf(buffer, sizeof buffer, "%.17g", (double)v); return buffer;
  }
  else if constexpr (is_integral_v<T>) return to_string(v);
  else if constexpr (is_vector<T>::value) {
    string out = "["; bool first = true;
    for (const auto& item : v) { if (!first) out += ","; first = false; out += to<typename T::value_type>(item); }
    return out + "]";
  } else static_assert(sizeof(T) == 0, "kiểu chưa hỗ trợ");
}
inline void emit(const char* marker, int index, double seconds, const string& json) {
  cout.flush(); fflush(stdout);
  printf("%s%d:%.6f:", marker, index, seconds);
  fputs(json.c_str(), stdout); fflush(stdout);
}
}  // namespace __cham
'''


_PROCESS_RUNTIME = C_PROCESS_RUNTIME.format(extern='extern "C"')


def build_cpp_source(
    signature: Signature, student_code: str, marker: str, case_cpu_seconds: float | None = None,
) -> str:
    declarations = []
    arguments = []
    for index, param in enumerate(signature.params):
        variable = f"__cham_a{index}"
        declarations.append(
            f"  {cpp_type(param.type)} {variable} = __cham::from<{cpp_type(param.type)}>(__cham_case.items[{index}]);"
        )
        arguments.append(variable)
    marker_literal = json.dumps(marker)
    call = f"__cham_solution.{signature.function_name}({', '.join(arguments)})"
    stop = (
        "  cout.flush(); __cham_unmute();\n"
        "  double __cham_seconds = (__cham_sys_clock() - __cham_start) / __CHAM_CLOCKS_PER_SEC;\n"
    )
    emit = f"  __cham::emit({marker_literal}, __cham_index, __cham_seconds, "
    if signature.return_type is not None:
        result = (
            f"  {cpp_type(signature.return_type)} __cham_result = {call};\n"
            f"{stop}"
            f"{emit}__cham::to<{cpp_type(signature.return_type)}>(__cham_result));"
        )
    elif signature.params:
        # Hàm void sửa tại chỗ: kết quả là tham số đầu tiên sau khi gọi (như LeetCode).
        first = signature.params[0]
        result = f"  {call};\n{stop}{emit}__cham::to<{cpp_type(first.type)}>(__cham_a0));"
    else:
        result = f"  {call};\n{stop}{emit}\"null\");"
    run_case = (
        "static void __cham_run_case(const __cham::J& __cham_case, int __cham_index) {\n"
        f"  if (__cham_case.kind != __cham::J::Array || __cham_case.items.size() != {len(signature.params)}) "
        "__cham::fail(\"sai số đối số\");\n"
        + "\n".join(declarations) + "\n"
        "  Solution __cham_solution;\n"
        "  long __cham_start = __cham_sys_clock();\n"
        "  cout.flush(); __cham_mute();\n"
        f"{result}\n"
        "}\n"
    )
    main = (
        "int main() {\n"
        "  string __cham_input((istreambuf_iterator<char>(cin)), istreambuf_iterator<char>());\n"
        "  __cham::Parser __cham_parser(__cham_input);\n"
        "  __cham::J __cham_cases = __cham_parser.value();\n"
        "  if (__cham_cases.kind != __cham::J::Array) __cham::fail(\"cần danh sách testcase\");\n"
        + c_case_loop(
            marker_literal, cpu_limit_seconds(case_cpu_seconds), "__cham_run_case",
            "(int)__cham_cases.items.size()", "__cham_cases.items[__cham_index]",
        )
        + "  return 0;\n"
        "}\n"
    )
    # #line giữ số dòng lỗi biên dịch khớp code sinh viên.
    return (
        f"{_RUNTIME}"
        f"{_PROCESS_RUNTIME}"
        '#line 1 "solution.cpp"\n'
        f"{student_code}\n"
        '#line 1 "cham_driver.cpp"\n'
        f"{run_case}"
        f"{main}"
    )
