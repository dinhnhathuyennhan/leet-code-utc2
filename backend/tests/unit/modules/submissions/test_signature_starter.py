"""Starter code sinh từ chữ ký: đúng dạng LeetCode cho từng ngôn ngữ."""
import pytest

from app.modules.submissions.judge0.signature import generate_starter, generate_starters, parse_signature


def sig(params, return_type, name="twoSum"):
    return parse_signature({
        "function_name": name,
        "params": [{"name": n, "type": t} for n, t in params],
        "return_type": return_type,
    })


TWO_SUM = sig([("nums", "int[]"), ("target", "int")], "int[]")


def test_two_sum_matches_leetcode_templates():
    assert generate_starters(TWO_SUM) == {
        "python": (
            "class Solution:\n"
            "    def twoSum(self, nums: List[int], target: int) -> List[int]:\n"
            "        \n"
        ),
        "javascript": (
            "/**\n"
            " * @param {number[]} nums\n"
            " * @param {number} target\n"
            " * @return {number[]}\n"
            " */\n"
            "var twoSum = function(nums, target) {\n"
            "    \n"
            "};\n"
        ),
        "c": (
            "/**\n"
            " * Note: The returned array must be malloced, assume caller calls free().\n"
            " */\n"
            "int* twoSum(int* nums, int numsSize, int target, int* returnSize) {\n"
            "    \n"
            "}\n"
        ),
        "cpp": (
            "class Solution {\n"
            "public:\n"
            "    vector<int> twoSum(vector<int>& nums, int target) {\n"
            "        \n"
            "    }\n"
            "};\n"
        ),
        "java": (
            "class Solution {\n"
            "    public int[] twoSum(int[] nums, int target) {\n"
            "        \n"
            "    }\n"
            "}\n"
        ),
    }


def test_matrix_types_in_every_language():
    signature = sig([("grid", "char[][]"), ("words", "string[]")], "string[][]", name="solve")
    starters = generate_starters(signature)
    assert "def solve(self, grid: List[List[str]], words: List[str]) -> List[List[str]]:" in starters["python"]
    assert " * @param {character[][]} grid" in starters["javascript"]
    assert " * @return {string[][]}" in starters["javascript"]
    assert "vector<vector<string>> solve(vector<vector<char>>& grid, vector<string>& words)" in starters["cpp"]
    assert "public String[][] solve(char[][] grid, String[] words)" in starters["java"]
    assert (
        "char*** solve(char** grid, int gridSize, int* gridColSize, char** words, int wordsSize, "
        "int* returnSize, int** returnColumnSizes)"
    ) in starters["c"]
    assert "*returnColumnSizes array" in starters["c"]


@pytest.mark.parametrize("return_type, python, js, cpp, java, c", [
    ("void", "-> None:", "@return {void}", "void f(", "public void f(", "void f(long long n, bool flag)"),
    ("bool", "-> bool:", "@return {boolean}", "bool f(", "public boolean f(", "bool f(long long n, bool flag)"),
    ("string", "-> str:", "@return {string}", "string f(", "public String f(", "char* f(long long n, bool flag)"),
    ("double", "-> float:", "@return {number}", "double f(", "public double f(", "double f(long long n, bool flag)"),
    ("char[]", "-> List[str]:", "@return {character[]}", "vector<char> f(", "public char[] f(",
     "char* f(long long n, bool flag, int* returnSize)"),
])
def test_scalar_and_void_returns(return_type, python, js, cpp, java, c):
    signature = sig([("n", "long"), ("flag", "bool")], return_type, name="f")
    starters = generate_starters(signature)
    assert python in starters["python"]
    assert js in starters["javascript"]
    assert cpp in starters["cpp"]
    assert java in starters["java"]
    assert c in starters["c"]
    assert "long long n, bool flag" in starters["cpp"]
    assert "long n, boolean flag" in starters["java"]


def test_any_signature_only_generates_python_and_javascript():
    signature = sig([("d", "any")], "any[]", name="f")
    starters = generate_starters(signature)
    assert set(starters) == {"python", "javascript"}
    assert "def f(self, d: Any) -> List[Any]:" in starters["python"]
    assert " * @param {*} d" in starters["javascript"]


def test_no_params():
    signature = sig([], "int", name="answer")
    assert "def answer(self) -> int:" in generate_starter(signature, "python")
    assert "var answer = function() {" in generate_starter(signature, "javascript")
    assert "int answer() {" in generate_starter(signature, "c")


def test_void_with_params_gets_leetcode_in_place_note():
    starters = generate_starters(sig([("nums", "int[]"), ("k", "int")], "void", name="rotate"))
    note = "Do not return anything, modify nums in-place instead."
    assert starters["python"] == (
        "class Solution:\n"
        "    def rotate(self, nums: List[int], k: int) -> None:\n"
        '        """\n'
        f"        {note}\n"
        '        """\n'
    )
    assert f" * @return {{void}} {note}\n" in starters["javascript"]
    assert "var rotate = function(nums, k) {" in starters["javascript"]
    assert "void rotate(vector<int>& nums, int k)" in starters["cpp"]
    assert "public void rotate(int[] nums, int k)" in starters["java"]
    assert "void rotate(int* nums, int numsSize, int k)" in starters["c"]


def test_void_without_params_has_no_in_place_note():
    starters = generate_starters(sig([], "void", name="ping"))
    assert "in-place" not in starters["python"] + starters["javascript"]
    assert starters["javascript"].count("@return {void}\n") == 1
