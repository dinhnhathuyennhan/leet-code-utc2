"""Biên dịch và chạy source sinh ra bằng toolchain trên máy, thay cho Judge0 trong test.

Dùng để kiểm tra driver chấm theo chữ ký thực sự chạy đúng (không chỉ so chuỗi source).
Ngôn ngữ nào thiếu toolchain thì test tương ứng được skip. Java biên dịch với
``--release 13`` để bắt cú pháp mới hơn bản OpenJDK 13 của Judge0.
"""
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

_TOOLS = {
    "python": [sys.executable],
    "javascript": ["node"],
    "c": ["gcc"],
    "cpp": ["g++"],
    "java": ["javac", "java"],
}
_FILES = {"python": "main.py", "javascript": "main.js", "c": "main.c", "cpp": "main.cpp", "java": "Main.java"}
TIMEOUT_SECONDS = 20


def toolchain_available(language: str) -> bool:
    return all(shutil.which(tool) for tool in _TOOLS[language])


@dataclass
class RunResult:
    stdout: str
    stderr: str
    exit_code: int


class CompileError(Exception):
    pass


class LocalProgram:
    """Một source đã biên dịch, chạy được nhiều lần với stdin khác nhau."""

    def __init__(self, language: str, source: str):
        self.language = language
        self._dir = tempfile.TemporaryDirectory()
        self.path = Path(self._dir.name)
        file = self.path / _FILES[language]
        file.write_text(source, encoding="utf-8")
        compile_command = {
            "c": ["gcc", "-O1", "-o", str(self.path / "main.exe"), str(file)],
            "cpp": ["g++", "-std=c++17", "-O1", "-o", str(self.path / "main.exe"), str(file)],
            "java": ["javac", "--release", "13", "-encoding", "US-ASCII", "-d", str(self.path), str(file)],
        }.get(language)
        if compile_command:
            done = subprocess.run(
                compile_command, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=120,
            )
            if done.returncode != 0:
                raise CompileError(done.stdout + done.stderr)
        self.run_command = {
            "python": [sys.executable, str(file)],
            "javascript": ["node", str(file)],
            "c": [str(self.path / "main.exe")],
            "cpp": [str(self.path / "main.exe")],
            "java": ["java", "-Xss64m", "-cp", str(self.path), "Main"],
        }[language]

    def run(self, stdin: str) -> RunResult:
        done = subprocess.run(
            self.run_command, input=stdin.encode("utf-8"), capture_output=True,
            timeout=TIMEOUT_SECONDS,
        )
        return RunResult(
            done.stdout.decode("utf-8", errors="replace").replace("\r\n", "\n"),
            done.stderr.decode("utf-8", errors="replace"),
            done.returncode,
        )

    def close(self) -> None:
        self._dir.cleanup()
