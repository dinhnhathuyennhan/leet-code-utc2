"""Driver JavaScript: ghép sau code sinh viên, gọi hàm cùng tên (``var f = function``).

Mọi testcase chạy chung một tiến trình (Node không fork được rẻ như C/Python), giống
LeetCode: biến toàn cục của sinh viên giữ giá trị giữa các testcase; mỗi testcase dùng
một đối tượng ``Solution`` mới.
"""
import json

from app.modules.submissions.judge0.signature.drivers._common import cpu_limit_seconds
from app.modules.submissions.judge0.signature.types import Signature

# Judge0 chạy Node.js 24 (id 201). Runtime vẫn không dùng cú pháp mới hơn Node.js 12
# (``?.``, ``??``...) để chạy được trên Judge0 gốc (id 63) khi quay về bằng JUDGE_LANGUAGES.
_TEMPLATE = """
;(function () {{
  var __chamFs = require("fs");
  var __chamUtil = require("util");
  var __chamMarker = {marker};
  var __chamCases = JSON.parse(__chamFs.readFileSync(0, "utf8"));
  function __chamFind() {{
    if (typeof {name} === "function") return {name};
    if (typeof Solution === "function" && typeof Solution.prototype.{name} === "function") {{
      var __chamSelf = new Solution();
      return function () {{ return __chamSelf.{name}.apply(__chamSelf, arguments); }};
    }}
    return null;
  }}
  var __chamVm = require("vm");
  // Gọi hàm qua vm có timeout (thời gian thực) để dừng được testcase lặp vô hạn; khi đó
  // chương trình thoát với lỗi và backend chạy lại riêng testcase này.
  function __chamCall(fn, args) {{
    if (!{timeout_ms}) return fn.apply(null, args);
    var box = {{ fn: fn, args: args, result: undefined }};
    __chamVm.runInNewContext("result = fn.apply(null, args)", box, {{ timeout: {timeout_ms} }});
    return box.result;
  }}
  var __chamLog = console.log;
  for (var __chamIndex = 0; __chamIndex < __chamCases.length; __chamIndex++) {{
    // Tách console.log của sinh viên (đi sang stderr) theo từng testcase.
    if (__chamIndex) process.stderr.write(__chamMarker);
    var __chamArgs = __chamCases[__chamIndex];
    var __chamFn = __chamFind();
    if (!__chamFn) {{
      process.stderr.write("Không tìm thấy hàm '{name}' trong bài làm.\\n");
      process.exit(1);
    }}
    var __chamStart = process.cpuUsage();
    // console.log của sinh viên đi sang stderr để không làm hỏng kết quả trên stdout.
    console.log = function () {{
      process.stderr.write(__chamUtil.format.apply(null, arguments) + "\\n");
    }};
    var __chamResult;
    try {{
      __chamResult = __chamCall(__chamFn, __chamArgs);
    }} catch (error) {{
      // Quá thời gian chờ (cao hơn giới hạn thật): báo quá giờ cho testcase này.
      if ({timeout_ms} && error && (error.code === "ERR_SCRIPT_EXECUTION_TIMEOUT"
          || /Script execution timed out/.test(String(error.message)))) {{
        console.log = __chamLog;
        process.stdout.write(__chamMarker + __chamIndex + ":TLE");
        process.exit(1);
      }}
      throw error;
    }} finally {{
      console.log = __chamLog;
    }}
    var __chamUsed = process.cpuUsage(__chamStart);
    {result_line}
    var __chamText = JSON.stringify(__chamResult === undefined ? null : __chamResult);
    process.stdout.write(
      __chamMarker + __chamIndex + ":" + ((__chamUsed.user + __chamUsed.system) / 1e6).toFixed(6) + ":"
      + (__chamText === undefined ? "null" : __chamText)
    );
  }}
}})();
"""


def build_javascript_source(
    signature: Signature, student_code: str, marker: str, case_cpu_seconds: float | None = None,
) -> str:
    # Hàm void sửa tại chỗ: kết quả là tham số đầu tiên sau khi gọi (như LeetCode).
    result_line = (
        "__chamResult = __chamArgs[0];"
        if signature.return_type is None and signature.params
        else ""
    )
    driver = _TEMPLATE.format(
        name=signature.function_name, marker=json.dumps(marker), result_line=result_line,
        timeout_ms=cpu_limit_seconds(case_cpu_seconds) * 2000,
    )
    return f"{student_code}\n{driver}"
