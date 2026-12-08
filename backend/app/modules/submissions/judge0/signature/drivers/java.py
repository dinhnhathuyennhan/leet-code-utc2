"""Driver Java: code sinh viên (class Solution) + runtime JSON + ``public class Main``.

Judge0 biên dịch file ``Main.java`` (id 204, JDK 21; id 62 OpenJDK 13 trên image gốc), nên:
- lớp của sinh viên không được ``public`` (driver tự bỏ ``public`` ở khai báo class/interface/enum);
- mọi dòng ``import`` được dồn lên dòng đầu, cùng các import driver nạp sẵn (như LeetCode),
  và dòng ``package`` bị bỏ. Số dòng của code sinh viên được giữ nguyên để lỗi biên dịch
  chỉ đúng dòng.
Runtime không dùng cú pháp mới hơn Java 13 (record, text block, switch biểu thức...) để vẫn
chạy được trên Judge0 gốc khi quay về id cũ bằng ``JUDGE_LANGUAGES``; code sinh viên thì dùng
được cú pháp Java 21.
"""
import json
import re

from app.modules.submissions.judge0.signature.drivers._common import cpu_limit_seconds
from app.modules.submissions.judge0.signature.starter import java_type
from app.modules.submissions.judge0.signature.types import Signature, TypeSpec

_DEFAULT_IMPORTS = "import java.util.*; import java.util.function.*; import java.util.stream.*; import java.io.*; import java.math.*;"

_IMPORT_LINE = re.compile(r"^\s*import\s+(?:static\s+)?[\w.]+(?:\.\*)?\s*;\s*$")
_PACKAGE_LINE = re.compile(r"^\s*package\s+[\w.]+\s*;\s*$")
_PUBLIC_TYPE = re.compile(
    r"^(?P<indent>\s*)public\s+(?P<modifiers>(?:(?:final|abstract|strictfp)\s+)*)(?P<kind>class|interface|enum)\b",
    re.M,
)

_RUNTIME = r'''
final class __ChamJson {
    private final String s;
    private int pos;
    private __ChamJson(String source) { s = source; }

    static RuntimeException fail(String message) {
        System.out.flush();
        System.err.println("Dữ liệu testcase không hợp lệ: " + message);
        System.exit(3);
        return new IllegalStateException(message);
    }

    static Object parse(String source) {
        __ChamJson parser = new __ChamJson(source);
        Object value = parser.value();
        parser.ws();
        if (parser.pos != source.length()) throw fail("dữ liệu thừa");
        return value;
    }

    private void ws() {
        while (pos < s.length()) {
            char c = s.charAt(pos);
            if (c != ' ' && c != '\n' && c != '\r' && c != '\t') break;
            pos++;
        }
    }

    private Object value() {
        ws();
        if (pos >= s.length()) throw fail("thiếu giá trị");
        char c = s.charAt(pos);
        if (c == '"') return string();
        if (c == '[') {
            pos++;
            List<Object> items = new ArrayList<>();
            ws();
            if (pos < s.length() && s.charAt(pos) == ']') { pos++; return items; }
            while (true) {
                items.add(value());
                ws();
                char separator = pos < s.length() ? s.charAt(pos++) : '\0';
                if (separator == ']') return items;
                if (separator != ',') throw fail("mảng sai");
            }
        }
        if (c == '{') {
            pos++;
            Map<String, Object> items = new LinkedHashMap<>();
            ws();
            if (pos < s.length() && s.charAt(pos) == '}') { pos++; return items; }
            while (true) {
                ws();
                String key = string();
                ws();
                if (pos >= s.length() || s.charAt(pos++) != ':') throw fail("object sai");
                items.put(key, value());
                ws();
                char separator = pos < s.length() ? s.charAt(pos++) : '\0';
                if (separator == '}') return items;
                if (separator != ',') throw fail("object sai");
            }
        }
        if (s.startsWith("true", pos)) { pos += 4; return Boolean.TRUE; }
        if (s.startsWith("false", pos)) { pos += 5; return Boolean.FALSE; }
        if (s.startsWith("null", pos)) { pos += 4; return null; }
        int start = pos;
        while (pos < s.length() && "+-0123456789.eE".indexOf(s.charAt(pos)) >= 0) pos++;
        String token = s.substring(start, pos);
        if (token.isEmpty()) throw fail("giá trị sai");
        try {
            if (token.indexOf('.') < 0 && token.indexOf('e') < 0 && token.indexOf('E') < 0) {
                return Long.parseLong(token);
            }
            return Double.parseDouble(token);
        } catch (NumberFormatException error) {
            throw fail("số sai");
        }
    }

    private String string() {
        if (pos >= s.length() || s.charAt(pos) != '"') throw fail("cần chuỗi");
        pos++;
        StringBuilder out = new StringBuilder();
        while (true) {
            if (pos >= s.length()) throw fail("chuỗi chưa đóng");
            char c = s.charAt(pos++);
            if (c == '"') return out.toString();
            if (c != '\\') { out.append(c); continue; }
            if (pos >= s.length()) throw fail("escape sai");
            char e = s.charAt(pos++);
            switch (e) {
                case '"': out.append('"'); break;
                case '\\': out.append('\\'); break;
                case '/': out.append('/'); break;
                case 'b': out.append('\b'); break;
                case 'f': out.append('\f'); break;
                case 'n': out.append('\n'); break;
                case 'r': out.append('\r'); break;
                case 't': out.append('\t'); break;
                case 'u':
                    if (pos + 4 > s.length()) throw fail("\\u sai");
                    try {
                        out.append((char) Integer.parseInt(s.substring(pos, pos + 4), 16));
                    } catch (NumberFormatException error) {
                        throw fail("\\u sai");
                    }
                    pos += 4;
                    break;
                default: throw fail("escape sai");
            }
        }
    }

    @SuppressWarnings("unchecked")
    static List<Object> list(Object o) {
        if (!(o instanceof List)) throw fail("cần mảng");
        return (List<Object>) o;
    }
    static long integer(Object o) {
        if (!(o instanceof Long)) throw fail("cần số nguyên");
        return (Long) o;
    }

    static int i0(Object o) { return (int) integer(o); }
    static long l0(Object o) { return integer(o); }
    static double d0(Object o) {
        if (!(o instanceof Number)) throw fail("cần số");
        return ((Number) o).doubleValue();
    }
    static boolean b0(Object o) {
        if (!(o instanceof Boolean)) throw fail("cần bool");
        return (Boolean) o;
    }
    static char c0(Object o) {
        if (!(o instanceof String) || ((String) o).length() != 1) throw fail("cần char");
        return ((String) o).charAt(0);
    }
    static String s0(Object o) {
        if (!(o instanceof String)) throw fail("cần string");
        return (String) o;
    }

    static int[] i1(Object o) { List<Object> v = list(o); int[] r = new int[v.size()]; for (int i = 0; i < r.length; i++) r[i] = i0(v.get(i)); return r; }
    static long[] l1(Object o) { List<Object> v = list(o); long[] r = new long[v.size()]; for (int i = 0; i < r.length; i++) r[i] = l0(v.get(i)); return r; }
    static double[] d1(Object o) { List<Object> v = list(o); double[] r = new double[v.size()]; for (int i = 0; i < r.length; i++) r[i] = d0(v.get(i)); return r; }
    static boolean[] b1(Object o) { List<Object> v = list(o); boolean[] r = new boolean[v.size()]; for (int i = 0; i < r.length; i++) r[i] = b0(v.get(i)); return r; }
    static char[] c1(Object o) { List<Object> v = list(o); char[] r = new char[v.size()]; for (int i = 0; i < r.length; i++) r[i] = c0(v.get(i)); return r; }
    static String[] s1(Object o) { List<Object> v = list(o); String[] r = new String[v.size()]; for (int i = 0; i < r.length; i++) r[i] = s0(v.get(i)); return r; }

    static int[][] i2(Object o) { List<Object> v = list(o); int[][] r = new int[v.size()][]; for (int i = 0; i < r.length; i++) r[i] = i1(v.get(i)); return r; }
    static long[][] l2(Object o) { List<Object> v = list(o); long[][] r = new long[v.size()][]; for (int i = 0; i < r.length; i++) r[i] = l1(v.get(i)); return r; }
    static double[][] d2(Object o) { List<Object> v = list(o); double[][] r = new double[v.size()][]; for (int i = 0; i < r.length; i++) r[i] = d1(v.get(i)); return r; }
    static boolean[][] b2(Object o) { List<Object> v = list(o); boolean[][] r = new boolean[v.size()][]; for (int i = 0; i < r.length; i++) r[i] = b1(v.get(i)); return r; }
    static char[][] c2(Object o) { List<Object> v = list(o); char[][] r = new char[v.size()][]; for (int i = 0; i < r.length; i++) r[i] = c1(v.get(i)); return r; }
    static String[][] s2(Object o) { List<Object> v = list(o); String[][] r = new String[v.size()][]; for (int i = 0; i < r.length; i++) r[i] = s1(v.get(i)); return r; }

    // Ghi JSON chỉ gồm ASCII (ký tự khác viết \\uXXXX) để không phụ thuộc bảng mã của JVM.
    static String w(String v) {
        if (v == null) return "null";
        StringBuilder out = new StringBuilder("\"");
        for (int i = 0; i < v.length(); i++) {
            char c = v.charAt(i);
            if (c == '"' || c == '\\') out.append('\\').append(c);
            else if (c == '\n') out.append("\\n");
            else if (c == '\r') out.append("\\r");
            else if (c == '\t') out.append("\\t");
            else if (c < 0x20 || c > 0x7e) out.append(String.format("\\u%04x", (int) c));
            else out.append(c);
        }
        return out.append('"').toString();
    }
    static String w(int v) { return Integer.toString(v); }
    static String w(long v) { return Long.toString(v); }
    static String w(double v) { return Double.isNaN(v) || Double.isInfinite(v) ? "null" : Double.toString(v); }
    static String w(boolean v) { return v ? "true" : "false"; }
    static String w(char v) { return w(String.valueOf(v)); }

    static String w(int[] v) { if (v == null) return "null"; StringBuilder b = new StringBuilder("["); for (int i = 0; i < v.length; i++) { if (i > 0) b.append(','); b.append(w(v[i])); } return b.append(']').toString(); }
    static String w(long[] v) { if (v == null) return "null"; StringBuilder b = new StringBuilder("["); for (int i = 0; i < v.length; i++) { if (i > 0) b.append(','); b.append(w(v[i])); } return b.append(']').toString(); }
    static String w(double[] v) { if (v == null) return "null"; StringBuilder b = new StringBuilder("["); for (int i = 0; i < v.length; i++) { if (i > 0) b.append(','); b.append(w(v[i])); } return b.append(']').toString(); }
    static String w(boolean[] v) { if (v == null) return "null"; StringBuilder b = new StringBuilder("["); for (int i = 0; i < v.length; i++) { if (i > 0) b.append(','); b.append(w(v[i])); } return b.append(']').toString(); }
    static String w(char[] v) { if (v == null) return "null"; StringBuilder b = new StringBuilder("["); for (int i = 0; i < v.length; i++) { if (i > 0) b.append(','); b.append(w(v[i])); } return b.append(']').toString(); }
    static String w(String[] v) { if (v == null) return "null"; StringBuilder b = new StringBuilder("["); for (int i = 0; i < v.length; i++) { if (i > 0) b.append(','); b.append(w(v[i])); } return b.append(']').toString(); }

    static String w(int[][] v) { if (v == null) return "null"; StringBuilder b = new StringBuilder("["); for (int i = 0; i < v.length; i++) { if (i > 0) b.append(','); b.append(w(v[i])); } return b.append(']').toString(); }
    static String w(long[][] v) { if (v == null) return "null"; StringBuilder b = new StringBuilder("["); for (int i = 0; i < v.length; i++) { if (i > 0) b.append(','); b.append(w(v[i])); } return b.append(']').toString(); }
    static String w(double[][] v) { if (v == null) return "null"; StringBuilder b = new StringBuilder("["); for (int i = 0; i < v.length; i++) { if (i > 0) b.append(','); b.append(w(v[i])); } return b.append(']').toString(); }
    static String w(boolean[][] v) { if (v == null) return "null"; StringBuilder b = new StringBuilder("["); for (int i = 0; i < v.length; i++) { if (i > 0) b.append(','); b.append(w(v[i])); } return b.append(']').toString(); }
    static String w(char[][] v) { if (v == null) return "null"; StringBuilder b = new StringBuilder("["); for (int i = 0; i < v.length; i++) { if (i > 0) b.append(','); b.append(w(v[i])); } return b.append(']').toString(); }
    static String w(String[][] v) { if (v == null) return "null"; StringBuilder b = new StringBuilder("["); for (int i = 0; i < v.length; i++) { if (i > 0) b.append(','); b.append(w(v[i])); } return b.append(']').toString(); }
}
'''

_READER_PREFIX = {"int": "i", "long": "l", "double": "d", "bool": "b", "char": "c", "string": "s"}


def _reader(type_spec: TypeSpec) -> str:
    return f"__ChamJson.{_READER_PREFIX[type_spec.base]}{type_spec.dims}"


def _prepare_student_code(student_code: str) -> tuple[str, list[str]]:
    """Gom import (thay bằng dòng trống để giữ số dòng), bỏ package, bỏ public ở class."""
    imports: list[str] = []
    lines = student_code.split("\n")
    for index, line in enumerate(lines):
        if _IMPORT_LINE.match(line):
            imports.append(line.strip())
            lines[index] = ""
        elif _PACKAGE_LINE.match(line):
            lines[index] = ""
    code = "\n".join(lines)
    code = _PUBLIC_TYPE.sub(lambda m: f"{m.group('indent')}{m.group('modifiers')}{m.group('kind')}", code)
    return code, imports


def build_java_source(
    signature: Signature, student_code: str, marker: str, case_cpu_seconds: float | None = None,
) -> str:
    code, imports = _prepare_student_code(student_code)
    declarations = []
    arguments = []
    for index, param in enumerate(signature.params):
        variable = f"__chamA{index}"
        declarations.append(
            f"        {java_type(param.type)} {variable} = {_reader(param.type)}(__chamArgs.get({index}));"
        )
        arguments.append(variable)
    call = f"new Solution().{signature.function_name}({', '.join(arguments)})"
    if signature.return_type is not None:
        invoke = f"            __chamResult = {call};"
        result_declaration = f"        {java_type(signature.return_type)} __chamResult;"
        output = "__ChamJson.w(__chamResult)"
    else:
        invoke = f"            {call};"
        result_declaration = ""
        # Hàm void sửa tại chỗ: kết quả là tham số đầu tiên sau khi gọi (như LeetCode).
        output = "__ChamJson.w(__chamA0)" if signature.params else '"null"'
    # Testcase chạy quá lâu (thời gian thực) thì dừng cả chương trình; backend chạy lại riêng.
    wait_ms = cpu_limit_seconds(case_cpu_seconds) * 2000
    main = (
        "public class Main {\n"
        "    static volatile Throwable __chamError;\n"
        "    static final PrintStream __chamStdout = System.out;\n"
        "    static long __chamCpu(java.lang.management.ThreadMXBean bean) {\n"
        "        long time = bean.isCurrentThreadCpuTimeSupported() ? bean.getCurrentThreadCpuTime() : -1;\n"
        "        return time >= 0 ? time : System.nanoTime();\n"
        "    }\n"
        "    static void __chamCase(Object __chamRaw, int __chamIndex) throws Exception {\n"
        "        List<Object> __chamArgs = __ChamJson.list(__chamRaw);\n"
        f"        if (__chamArgs.size() != {len(signature.params)}) throw __ChamJson.fail(\"sai số đối số\");\n"
        + "".join(line + "\n" for line in declarations)
        + (result_declaration + "\n" if result_declaration else "")
        + "        java.lang.management.ThreadMXBean __chamBean = java.lang.management.ManagementFactory.getThreadMXBean();\n"
        "        long __chamStart = __chamCpu(__chamBean);\n"
        "        PrintStream __chamOut = System.out;\n"
        # System.out của sinh viên đi sang stderr để không làm hỏng kết quả trên stdout.
        "        System.setOut(System.err);\n"
        "        try {\n"
        f"{invoke}\n"
        "        } finally {\n"
        "            System.out.flush();\n"
        "            System.setOut(__chamOut);\n"
        "        }\n"
        "        double __chamSeconds = (__chamCpu(__chamBean) - __chamStart) / 1e9;\n"
        f"        __chamOut.print({json.dumps(marker)} + __chamIndex + \":\""
        " + String.format(java.util.Locale.ROOT, \"%.6f\", __chamSeconds) + \":\""
        f" + {output});\n"
        "        __chamOut.flush();\n"
        "    }\n"
        "    public static void main(String[] __chamMainArgs) throws Exception {\n"
        "        String __chamInput = new String(System.in.readAllBytes(), java.nio.charset.StandardCharsets.UTF_8);\n"
        "        List<Object> __chamCases = __ChamJson.list(__ChamJson.parse(__chamInput));\n"
        "        for (int __chamI = 0; __chamI < __chamCases.size(); __chamI++) {\n"
        "            if (__chamI > 0) {\n"
        f"                System.err.print({json.dumps(marker)});\n"
        "                System.err.flush();\n"
        "            }\n"
        "            final Object __chamRaw = __chamCases.get(__chamI);\n"
        "            final int __chamIndex = __chamI;\n"
        # Mỗi testcase một thread (stack 64 MB cho đệ quy sâu); biến static của sinh viên
        # giữ giá trị giữa các testcase như LeetCode, mỗi testcase dùng Solution mới.
        "            Thread __chamThread = new Thread(null, () -> {\n"
        "                try {\n"
        "                    __chamCase(__chamRaw, __chamIndex);\n"
        "                } catch (Throwable error) {\n"
        "                    __chamError = error;\n"
        "                }\n"
        "            }, \"main\", 64L << 20);\n"
        "            __chamThread.setDaemon(true);\n"
        "            __chamThread.start();\n"
        f"            __chamThread.join({wait_ms});\n"
        "            if (__chamThread.isAlive()) {\n"
        # Quá thời gian chờ (cao hơn giới hạn thật): báo quá giờ cho testcase này.
        # System.out lúc này có thể vẫn đang chuyển sang stderr: in qua stdout gốc.
        f"                __chamStdout.print({json.dumps(marker)} + __chamIndex + \":TLE\");\n"
        "                __chamStdout.flush();\n"
        "                Runtime.getRuntime().halt(1);\n"
        "            }\n"
        "            if (__chamError != null) {\n"
        "                System.out.flush();\n"
        "                System.err.print(\"Exception in thread \\\"main\\\" \");\n"
        "                __chamError.printStackTrace();\n"
        "                System.err.flush();\n"
        "                System.exit(1);\n"
        "            }\n"
        "        }\n"
        "        System.out.flush();\n"
        "    }\n"
        "}\n"
    )
    header = " ".join([_DEFAULT_IMPORTS, *imports])
    return _ascii_only(f"{header} {code}\n{_RUNTIME}\n{main}")


def _ascii_only(source: str) -> str:
    """Đổi mọi ký tự ngoài ASCII thành ``\\uXXXX``.

    javac xử lý ``\\uXXXX`` ở mọi nơi (chuỗi, ký tự, comment) trước khi phân tích cú pháp,
    nên source tương đương nhưng không còn phụ thuộc bảng mã mặc định của javac trên Judge0
    (locale ASCII sẽ báo "unmappable character" với comment tiếng Việt).
    """
    if source.isascii():
        return source
    out = []
    for char in source:
        if char.isascii():
            out.append(char)
            continue
        encoded = char.encode("utf-16-be")
        for offset in range(0, len(encoded), 2):
            out.append(f"\\u{int.from_bytes(encoded[offset:offset + 2], 'big'):04x}")
    return "".join(out)
