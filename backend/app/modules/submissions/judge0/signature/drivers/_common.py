"""Phần dùng chung của các driver chạy nhiều testcase trong một lần chạy."""
import math


def cpu_limit_seconds(case_cpu_seconds: float | None) -> int:
    """Giới hạn CPU (giây nguyên, cho ``RLIMIT_CPU``) của tiến trình con chạy một testcase.

    Lỏng hơn giới hạn thật một chút: test vượt mức này bị dừng sớm thay vì ăn hết thời
    gian của cả lần chạy; backend chạy lại riêng test đó để Judge0 kết luận đúng TLE.
    0 = không đặt giới hạn riêng.
    """
    if not case_cpu_seconds or case_cpu_seconds <= 0:
        return 0
    return math.ceil(case_cpu_seconds) + 1


# Khai báo hàm hệ thống bằng asm label (tên riêng có tiền tố __cham_sys_) thay vì include
# <unistd.h>/<sys/wait.h>/<time.h>: các header đó khai báo những tên hay đụng với code
# sinh viên (time, read, link, pause...). ``{extern}`` là ``extern`` (C) hoặc ``extern "C"`` (C++).
C_PROCESS_RUNTIME = r'''
#if defined(__linux__)
#define __CHAM_FORK 1
#define __CHAM_CLOCKS_PER_SEC 1000000.0
{extern} int __cham_sys_fork(void) __asm__("fork");
{extern} int __cham_sys_waitpid(int, int *, int) __asm__("waitpid");
{extern} void __cham_sys_exit(int) __asm__("_exit");
{extern} int __cham_sys_dup(int) __asm__("dup");
{extern} int __cham_sys_dup2(int, int) __asm__("dup2");
{extern} int __cham_sys_close(int) __asm__("close");
{extern} long __cham_sys_clock(void) __asm__("clock");
struct __cham_rlimit {{ unsigned long cur, max; }};
{extern} int __cham_sys_getrlimit(int, struct __cham_rlimit *) __asm__("getrlimit");
{extern} int __cham_sys_setrlimit(int, const struct __cham_rlimit *) __asm__("setrlimit");
static void __cham_limit_cpu(unsigned long seconds) {{
  struct __cham_rlimit limit;
  if (!seconds || __cham_sys_getrlimit(0 /* RLIMIT_CPU */, &limit) != 0) return;
  if (limit.cur > seconds) limit.cur = seconds < limit.max ? seconds : limit.max;
  __cham_sys_setrlimit(0, &limit);
}}
#else /* Windows: chỉ dùng khi chạy test trên máy, mọi testcase chạy chung tiến trình */
#define __CHAM_FORK 0
#define __CHAM_CLOCKS_PER_SEC 1000.0
{extern} int __cham_sys_dup(int) __asm__("_dup");
{extern} int __cham_sys_dup2(int, int) __asm__("_dup2");
{extern} int __cham_sys_close(int) __asm__("_close");
{extern} long __cham_sys_clock(void) __asm__("clock");
#endif
static int __cham_saved_stdout = -1;
/* printf/cout của sinh viên đi sang stderr trong lúc hàm chạy, để không làm hỏng kết quả. */
static void __cham_mute(void) {{
  fflush(stdout);
  __cham_saved_stdout = __cham_sys_dup(1);
  __cham_sys_dup2(2, 1);
}}
static void __cham_unmute(void) {{
  fflush(stdout);
  __cham_sys_dup2(__cham_saved_stdout, 1);
  __cham_sys_close(__cham_saved_stdout);
}}
'''


def c_case_loop(marker_literal: str, cpu_limit: int, run_case: str, count: str, item: str) -> str:
    """Vòng lặp testcase trong ``main`` của C/C++: mỗi testcase một tiến trình con (fork).

    Tiến trình con lỗi (exception, segfault, quá giới hạn CPU, exit khác 0) thì dừng luôn
    với mã 1; backend chạy lại riêng từng testcase còn lại để biết đúng lỗi.
    """
    return (
        f"  for (int __cham_index = 0; __cham_index < {count}; __cham_index++) {{\n"
        f"    if (__cham_index) fputs({marker_literal}, stderr);\n"
        "    fflush(stdout); fflush(stderr);\n"
        "#if __CHAM_FORK\n"
        "    int __cham_pid = __cham_sys_fork();\n"
        "    if (__cham_pid < 0) return 1;\n"
        "    if (__cham_pid == 0) {\n"
        f"      __cham_limit_cpu({cpu_limit});\n"
        f"      {run_case}({item}, __cham_index);\n"
        "      fflush(stdout); fflush(stderr);\n"
        "      __cham_sys_exit(0);\n"
        "    }\n"
        "    int __cham_status = 0;\n"
        "    if (__cham_sys_waitpid(__cham_pid, &__cham_status, 0) < 0) return 1;\n"
        "    if (__cham_status != 0) {\n"
        # Bị dừng bởi SIGXCPU (24) vì vượt giới hạn CPU riêng (cao hơn giới hạn thật): quá giờ.
        f"      if ({cpu_limit} && (__cham_status & 0x7f) == 24) {{\n"
        f"        printf(\"%s%d:TLE\", {marker_literal}, __cham_index);\n"
        "        fflush(stdout);\n"
        "      }\n"
        "      return 1;\n"
        "    }\n"
        "#else\n"
        f"    {run_case}({item}, __cham_index);\n"
        "#endif\n"
        "  }\n"
    )
