"""Đo thời gian chấm trên Judge0 thật: chạy riêng từng testcase so với chạy chung nhiều testcase.

Chạy (trong ``backend/``, cần Judge0 đang chạy, KHÔNG cần DB):
    python -m tools.bench_grading                      # 5 ngôn ngữ, 30 testcase
    python -m tools.bench_grading --n 50 --languages cpp java
    python -m tools.bench_grading --parallel 10        # thêm phép đo 10 bài nộp cùng lúc

Mỗi (ngôn ngữ, kiểu bài làm) được chấm bằng cả hai cách qua đúng code của backend
(``_grade_each_in_chunks`` = cách cũ, ``_grade_in_chunks`` khi bật ``JUDGE_BATCH_TESTCASES``)
và PHẢI ra cùng kết luận cho từng testcase. Kiểu bài làm:
- ``correct``: đúng mọi testcase;
- ``wrong``: sai một phần testcase;
- ``crash``: lỗi runtime ở một testcase giữa chừng;
- ``tle``: lặp vô hạn ở một testcase;
- ``state``: dùng biến toàn cục (C, C++, Python chạy mỗi testcase trong tiến trình con nên
  vẫn đúng; Java/JavaScript giữ biến giữa các testcase như LeetCode nên không đo).
"""

import argparse
import os
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
load_dotenv(os.path.join(_REPO_ROOT, ".env"))

from app.core import config  # noqa: E402
from app.modules.submissions.judge0 import service as judge_service  # noqa: E402
from app.modules.submissions.judge0.schemas import CodeRequest  # noqa: E402

SIGNATURE = {
    "function_name": "twoSum",
    "params": [{"name": "nums", "type": "int[]"}, {"name": "target", "type": "int"}],
    "return_type": "int[]",
}
BASE_LENGTH = 50  # testcase thứ k có len(nums) = BASE_LENGTH + k
CRASH_AT = 5
TLE_AT = 7

# Lời giải bằng bảng băm; {pre} chạy đầu hàm, {fix} sửa kết quả r trước khi trả về.
TEMPLATES = {
    "python": (
        "seen = []\n"
        "class Solution:\n"
        "    def twoSum(self, nums, target):\n"
        "        n = len(nums)\n"
        "        {pre}\n"
        "        d = {{}}\n"
        "        for i, x in enumerate(nums):\n"
        "            if target - x in d:\n"
        "                r = [d[target - x], i]\n"
        "                {fix}\n"
        "                return r\n"
        "            d[x] = i\n"
    ),
    "javascript": (
        "var seen = 0;\n"
        "var twoSum = function(nums, target) {{\n"
        "    var n = nums.length;\n"
        "    {pre}\n"
        "    var d = new Map();\n"
        "    for (var i = 0; i < n; i++) {{\n"
        "        if (d.has(target - nums[i])) {{\n"
        "            var r = [d.get(target - nums[i]), i];\n"
        "            {fix}\n"
        "            return r;\n"
        "        }}\n"
        "        d.set(nums[i], i);\n"
        "    }}\n"
        "    return [];\n"
        "}};\n"
    ),
    "c": (
        "static int seen = 0;\n"
        "int* twoSum(int* nums, int numsSize, int target, int* returnSize) {{\n"
        "    int n = numsSize;\n"
        "    {pre}\n"
        "    int* r = malloc(2 * sizeof(int));\n"
        "    *returnSize = 2;\n"
        "    for (int i = 0; i < n; i++)\n"
        "        for (int j = i + 1; j < n; j++)\n"
        "            if (nums[i] + nums[j] == target) {{ r[0] = i; r[1] = j; {fix} return r; }}\n"
        "    *returnSize = 0;\n"
        "    return r;\n"
        "}}\n"
    ),
    "cpp": (
        "int seen = 0;\n"
        "class Solution {{\n"
        "public:\n"
        "    vector<int> twoSum(vector<int>& nums, int target) {{\n"
        "        int n = nums.size();\n"
        "        {pre}\n"
        "        unordered_map<int, int> d;\n"
        "        for (int i = 0; i < n; i++) {{\n"
        "            auto it = d.find(target - nums[i]);\n"
        "            if (it != d.end()) {{ vector<int> r = {{it->second, i}}; {fix} return r; }}\n"
        "            d[nums[i]] = i;\n"
        "        }}\n"
        "        return {{}};\n"
        "    }}\n"
        "}};\n"
    ),
    "java": (
        "class Solution {{\n"
        "    static int seen = 0;\n"
        "    public int[] twoSum(int[] nums, int target) {{\n"
        "        int n = nums.length;\n"
        "        {pre}\n"
        "        Map<Integer, Integer> d = new HashMap<>();\n"
        "        for (int i = 0; i < n; i++) {{\n"
        "            Integer k = d.get(target - nums[i]);\n"
        "            if (k != null) {{ int[] r = new int[]{{k, i}}; {fix} return r; }}\n"
        "            d.put(nums[i], i);\n"
        "        }}\n"
        "        return new int[0];\n"
        "    }}\n"
        "}}\n"
    ),
}

CRASH_LEN = BASE_LENGTH + CRASH_AT
TLE_LEN = BASE_LENGTH + TLE_AT
# (pre, fix) cho từng kiểu bài làm
VARIANTS = {
    "correct": dict.fromkeys(TEMPLATES, ("", "")),
    "wrong": {
        "python": ("", "if n % 3 == 0: r = r[::-1]"),
        "javascript": ("", "if (n % 3 === 0) r.reverse();"),
        "c": ("", "if (n % 3 == 0) { int t = r[0]; r[0] = r[1]; r[1] = t; }"),
        "cpp": ("", "if (n % 3 == 0) swap(r[0], r[1]);"),
        "java": ("", "if (n % 3 == 0) { int t = r[0]; r[0] = r[1]; r[1] = t; }"),
    },
    "crash": {
        "python": (f"if n == {CRASH_LEN}: raise ValueError('hỏng')", ""),
        "javascript": (f"if (n === {CRASH_LEN}) null.x;", ""),
        "c": (f"if (n == {CRASH_LEN}) abort();", ""),
        "cpp": (f"if (n == {CRASH_LEN}) throw runtime_error(\"hỏng\");", ""),
        "java": (f"if (n == {CRASH_LEN}) throw new RuntimeException(\"hỏng\");", ""),
    },
    "tle": {
        "python": (f"while n == {TLE_LEN}: pass", ""),
        "javascript": (f"while (n === {TLE_LEN}) {{}}", ""),
        "c": (f"volatile long spin = 0; while (n == {TLE_LEN}) spin++;", ""),
        "cpp": (f"volatile long spin = 0; while (n == {TLE_LEN}) spin++;", ""),
        "java": (f"long spin = 0; while (n == {TLE_LEN}) spin++; if (spin < 0) return null;", ""),
    },
    "state": {
        "python": ("seen.append(1)", "r[0] += len(seen) - 1"),
        "c": ("seen++;", "r[0] += seen - 1;"),
        "cpp": ("seen++;", "r[0] += seen - 1;"),
    },
}


def solution(language: str, variant: str) -> str:
    pre, fix = VARIANTS[variant][language]
    return TEMPLATES[language].format(pre=pre, fix=fix)


def make_testcases(count: int, seed: int = 2026) -> list[SimpleNamespace]:
    """two_sum có đúng một cặp: mọi số chia hết cho 4 trừ hai số ≡ 1 (mod 4)."""
    rng = random.Random(seed)
    testcases = []
    for k in range(count):
        n = BASE_LENGTH + k
        values = rng.sample(range(-250_000, 250_000), n)
        nums = [4 * v for v in values]
        i, j = sorted(rng.sample(range(n), 2))
        nums[i] = 4 * rng.randrange(-200_000, 200_000) + 1
        nums[j] = 4 * rng.randrange(-200_000, 200_000) + 1
        testcases.append(SimpleNamespace(
            testcase_id=k + 1,
            input=f"[[{','.join(map(str, nums))}],{nums[i] + nums[j]}]",
            expected_output=f"[{i},{j}]",
            is_sample=k < 3,
        ))
    return testcases


PROBLEM = SimpleNamespace(signature=SIGNATURE, time_limit_seconds=1, problem_id=0)


def grade_each(language, code, testcases):
    return judge_service._grade_each_in_chunks(
        PROBLEM, CodeRequest(language=language, code=code), testcases, None, lambda saved: None,
    )


def grade_batched(language, code, testcases):
    config.JUDGE_BATCH_TESTCASES = True
    return judge_service._grade_in_chunks(
        PROBLEM, CodeRequest(language=language, code=code), testcases, None, lambda saved: None,
    )


def timed(grade, *args):
    started = time.monotonic()
    judged = grade(*args)
    return time.monotonic() - started, [status for _, status, _ in judged]


def summary(statuses: list[str]) -> str:
    counts: dict[str, int] = {}
    for status in statuses:
        counts[status] = counts.get(status, 0) + 1
    return ", ".join(f"{name}={count}" for name, count in counts.items())


def overall(statuses: list[str]) -> str:
    return next((status for status in statuses if status != "accepted"), "accepted")


def same_verdicts(each: list[str], batched: list[str]) -> bool:
    """Kết luận chung giống nhau, và mọi testcase cả hai cách đều chấm thì cùng kết luận.

    ``skipped`` (không chấm vì dừng sớm sau TLE) phụ thuộc thứ tự gửi testcase của từng cách
    nên không so: cách cũ bỏ các lô sau lô có TLE, cách chạy chung đã có kết luận thật
    của các lần chạy khác.
    """
    return overall(each) == overall(batched) and all(
        a == b for a, b in zip(each, batched, strict=True) if "skipped" not in (a, b)
    )


def compare(languages, testcases) -> int:
    failed = 0
    print(f"{'ngôn ngữ':10} {'bài làm':8} {'riêng (s)':>10} {'chung (s)':>10} {'nhanh hơn':>10}  kết luận")
    for language in languages:
        for variant, codes in VARIANTS.items():
            if language not in codes:
                continue
            code = solution(language, variant)
            batched_time, batched = timed(grade_batched, language, code, testcases)
            if variant == "state":
                ok = batched == ["accepted"] * len(testcases)
                print(f"{language:10} {variant:8} {'-':>10} {batched_time:10.2f} {'-':>10}  "
                      f"{'PASS' if ok else 'FAIL'} chung: {summary(batched)}")
                failed += not ok
                continue
            each_time, each = timed(grade_each, language, code, testcases)
            ok = same_verdicts(each, batched)
            print(
                f"{language:10} {variant:8} {each_time:10.2f} {batched_time:10.2f} "
                f"{each_time / batched_time:9.1f}x  {'PASS' if ok else 'FAIL'} {summary(batched)}"
            )
            if not ok:
                failed += 1
                diff = [(i + 1, a, b) for i, (a, b) in enumerate(zip(each, batched, strict=True)) if a != b]
                print(f"           khác nhau (testcase, riêng, chung): {diff}")
    return failed


def parallel(languages, testcases, count: int) -> None:
    print(f"\n{count} bài nộp đúng cùng lúc (mỗi ngôn ngữ), tổng thời gian tới khi chấm xong:")
    for language in languages:
        code = solution(language, "correct")
        line = f"{language:10}"
        for name, grade in (("riêng", grade_each), ("chung", grade_batched)):
            started = time.monotonic()
            with ThreadPoolExecutor(max_workers=count) as pool:
                jobs = [pool.submit(grade, language, code, testcases) for _ in range(count)]
                for job in jobs:
                    job.result()
            line += f"  {name}: {time.monotonic() - started:6.2f}s"
        print(line)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--n", type=int, default=30, help="số testcase (mặc định 30)")
    parser.add_argument("--languages", nargs="+", default=list(TEMPLATES), choices=list(TEMPLATES))
    parser.add_argument("--parallel", type=int, default=0, help="số bài nộp đồng thời để đo tải")
    args = parser.parse_args()

    print("=" * 74)
    print(f"BENCH CHẤM BÀI -> {config.JUDGE0_URL}  testcase={args.n}  "
          f"JUDGE_CASES_PER_RUN={config.JUDGE_CASES_PER_RUN}")
    print("=" * 74)
    testcases = make_testcases(args.n)
    failed = compare(args.languages, testcases)
    if args.parallel:
        parallel(args.languages, testcases, args.parallel)
    print("=" * 74)
    print("RESULT:", "mọi kết luận khớp" if not failed else f"{failed} trường hợp KHÁC kết luận")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
