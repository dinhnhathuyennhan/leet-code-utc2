"""Driver Python: chạy code sinh viên như một module riêng rồi gọi hàm theo chữ ký.

Code sinh viên được ``compile`` với tên file ``solution.py`` thay vì ghép thẳng vào file
nguồn, nhờ đó:
- số dòng trong lỗi cú pháp/traceback khớp đúng code sinh viên, dù driver nạp sẵn
  ``from typing import *`` và các module hay dùng như LeetCode;
- traceback chỉ còn các frame của ``solution.py``, không lộ code driver;
- biến của driver không lẫn vào namespace của sinh viên.
"""
from app.modules.submissions.judge0.signature.drivers._common import cpu_limit_seconds
from app.modules.submissions.judge0.signature.types import Signature

# Giống môi trường Python3 của LeetCode: các tên này dùng được mà không cần import.
# Judge0 chạy Python 3.14 (id 200). Prelude chỉ dùng tên có từ 3.8 (vd không có
# functools.cache) để chạy được trên Judge0 gốc (id 71) khi quay về bằng JUDGE_LANGUAGES.
_PRELUDE = (
    "from typing import *\n"
    "import collections, heapq, bisect, math, itertools, functools, string, re, random, operator\n"
    "from collections import deque, defaultdict, Counter, OrderedDict\n"
    "from heapq import heappush, heappop, heapify, heappushpop, heapreplace, nlargest, nsmallest\n"
    "from bisect import bisect_left, bisect_right, insort, insort_left, insort_right\n"
    "from functools import lru_cache, reduce, cmp_to_key\n"
    "from itertools import accumulate, combinations, permutations, product, chain, groupby\n"
    "from math import inf, gcd, sqrt, ceil, floor, comb, factorial, log2, isqrt\n"
)

_TEMPLATE = '''import json as _cham_json
import linecache as _cham_linecache
import os as _cham_os
import sys as _cham_sys
import time as _cham_time
import traceback as _cham_traceback

_CHAM_FILE = "solution.py"
_CHAM_SOURCE = {source!r}
_CHAM_PRELUDE = {prelude!r}
_CHAM_MARKER = {marker!r}
_CHAM_CPU_LIMIT = {cpu_limit!r}
_CHAM_FORK = hasattr(_cham_os, "fork")


def _cham_exit(code):
    _cham_sys.stdout.flush()
    _cham_sys.stderr.flush()
    _cham_os._exit(code)


def _cham_report(error):
    frames = [
        frame for frame in _cham_traceback.extract_tb(error.__traceback__)
        if frame.filename == _CHAM_FILE
    ]
    text = "".join(_cham_traceback.format_exception_only(type(error), error))
    if frames:
        text = "Traceback (most recent call last):\\n" + "".join(_cham_traceback.format_list(frames)) + text
    _cham_sys.stderr.write(text)
    _cham_exit(1)


def _cham_case(code, index, args):
    start = _cham_time.process_time()
    namespace = {{"__name__": "solution", "__builtins__": __builtins__}}
    exec(_CHAM_PRELUDE, namespace)
    real_stdout = _cham_sys.stdout
    # print() của sinh viên đi sang stderr để không làm hỏng kết quả trên stdout.
    _cham_sys.stdout = _cham_sys.stderr
    try:
        exec(code, namespace)
        function = None
        solution_class = namespace.get("Solution")
        if isinstance(solution_class, type) and callable(getattr(solution_class, {name!r}, None)):
            function = getattr(solution_class(), {name!r})
        elif callable(namespace.get({name!r})):
            function = namespace[{name!r}]
        if function is None:
            _cham_sys.stderr.write("Không tìm thấy hàm '{name}' trong bài làm (class Solution).\\n")
            _cham_exit(1)
        result = function(*args)
    except Exception as error:
        _cham_report(error)
    finally:
        _cham_sys.stdout.flush()
        _cham_sys.stdout = real_stdout
    {result_line}
    seconds = _cham_time.process_time() - start
    real_stdout.write("%s%d:%.6f:%s" % (
        _CHAM_MARKER, index, seconds, _cham_json.dumps(result, separators=(",", ":"))
    ))
    real_stdout.flush()


def _cham_main():
    _cham_linecache.cache[_CHAM_FILE] = (
        len(_CHAM_SOURCE), None, _CHAM_SOURCE.splitlines(True), _CHAM_FILE
    )
    try:
        code = compile(_CHAM_SOURCE, _CHAM_FILE, "exec")
    except (SyntaxError, ValueError) as error:
        _cham_report(error)
    # Nạp sẵn module của prelude ở tiến trình cha để tiến trình con không phải import lại.
    exec(_CHAM_PRELUDE, {{}})
    cases = _cham_json.loads(_cham_sys.stdin.buffer.read().decode("utf-8"))
    for index, args in enumerate(cases):
        if index:
            # Tách print của sinh viên (đi sang stderr) theo từng testcase.
            _cham_sys.stderr.write(_CHAM_MARKER)
        _cham_sys.stdout.flush()
        _cham_sys.stderr.flush()
        if not _CHAM_FORK:  # Windows (chỉ khi chạy test trên máy): chạy chung tiến trình
            _cham_case(code, index, args)
            continue
        # Mỗi testcase chạy trong một tiến trình con: biến toàn cục không lẫn giữa các
        # testcase, test lỗi/quá giờ không kéo theo các test khác.
        pid = _cham_os.fork()
        if pid == 0:
            if _CHAM_CPU_LIMIT:
                import resource
                _, hard = resource.getrlimit(resource.RLIMIT_CPU)
                soft = _CHAM_CPU_LIMIT if hard == resource.RLIM_INFINITY else min(_CHAM_CPU_LIMIT, hard)
                resource.setrlimit(resource.RLIMIT_CPU, (soft, hard))
            _cham_case(code, index, args)
            _cham_exit(0)
        _, status = _cham_os.waitpid(pid, 0)
        if status != 0:
            # Bị dừng vì vượt giới hạn CPU riêng (cao hơn giới hạn thật): chắc chắn quá giờ.
            if _CHAM_CPU_LIMIT and _cham_os.WIFSIGNALED(status) and _cham_os.WTERMSIG(status) == 24:
                _cham_sys.stdout.write("%s%d:TLE" % (_CHAM_MARKER, index))
            # Dừng: backend chạy lại riêng testcase lỗi, các testcase sau chạy vòng sau.
            _cham_exit(1)
    _cham_exit(0)


_cham_main()
'''


def build_python_source(
    signature: Signature, student_code: str, marker: str, case_cpu_seconds: float | None = None,
) -> str:
    # Hàm void sửa tại chỗ: kết quả là tham số đầu tiên sau khi gọi (như LeetCode).
    result_line = (
        "result = args[0]" if signature.return_type is None and signature.params else "pass"
    )
    return _TEMPLATE.format(
        source=student_code,
        prelude=_PRELUDE,
        name=signature.function_name,
        marker=marker,
        result_line=result_line,
        cpu_limit=cpu_limit_seconds(case_cpu_seconds),
    )
