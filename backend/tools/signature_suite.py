"""Bộ đề kiểm thử driver chấm theo chữ ký: phủ mọi kiểu của hệ kiểu v1.

Mỗi đề có chữ ký, lời giải ĐÚNG bằng mọi ngôn ngữ chữ ký hỗ trợ, và các testcase
(đối số, kết quả mong đợi). Dùng bởi:
- ``tests/unit/modules/submissions/test_signature_drivers.py`` (chạy bằng toolchain trên máy);
- ``tools/live_judge_check.py`` (chạy trên Judge0 thật).
"""
from dataclasses import dataclass, field
from typing import Any


@dataclass
class SuiteProblem:
    name: str
    signature: dict
    solutions: dict[str, str]
    cases: list[tuple[list, Any]] = field(default_factory=list)


def _sig(name, params, return_type):
    return {
        "function_name": name,
        "params": [{"name": n, "type": t} for n, t in params],
        "return_type": return_type,
    }


PROBLEMS: list[SuiteProblem] = [
    SuiteProblem(
        "two_sum",
        _sig("twoSum", [("nums", "int[]"), ("target", "int")], "int[]"),
        {
            "python": """class Solution:
    def twoSum(self, nums: List[int], target: int) -> List[int]:
        seen = {}
        for i, x in enumerate(nums):
            if target - x in seen:
                return [seen[target - x], i]
            seen[x] = i
        return []
""",
            "javascript": """/**
 * @param {number[]} nums
 * @param {number} target
 * @return {number[]}
 */
var twoSum = function(nums, target) {
    const seen = new Map();
    for (let i = 0; i < nums.length; i++) {
        if (seen.has(target - nums[i])) return [seen.get(target - nums[i]), i];
        seen.set(nums[i], i);
    }
    return [];
};
""",
            "c": """int* twoSum(int* nums, int numsSize, int target, int* returnSize) {
    int* result = malloc(2 * sizeof(int));
    for (int i = 0; i < numsSize; i++)
        for (int j = i + 1; j < numsSize; j++)
            if ((long long)nums[i] + nums[j] == target) {
                result[0] = i; result[1] = j; *returnSize = 2; return result;
            }
    *returnSize = 0;
    return result;
}
""",
            "cpp": """class Solution {
public:
    vector<int> twoSum(vector<int>& nums, int target) {
        unordered_map<int, int> seen;
        for (int i = 0; i < (int)nums.size(); i++) {
            auto it = seen.find(target - nums[i]);
            if (it != seen.end()) return {it->second, i};
            seen[nums[i]] = i;
        }
        return {};
    }
};
""",
            "java": """class Solution {
    public int[] twoSum(int[] nums, int target) {
        Map<Integer, Integer> seen = new HashMap<>();
        for (int i = 0; i < nums.length; i++) {
            if (seen.containsKey(target - nums[i])) return new int[]{seen.get(target - nums[i]), i};
            seen.put(nums[i], i);
        }
        return new int[0];
    }
}
""",
        },
        [([[2, 7, 11, 15], 9], [0, 1]), ([[3, 2, 4], 6], [1, 2]), ([[3, 3], 6], [0, 1]),
         ([[-2147483648, 5, 2147483647], -1], [0, 2]), ([[1, 2], 100], [])],
    ),
    SuiteProblem(
        "transpose",
        _sig("transpose", [("matrix", "int[][]")], "int[][]"),
        {
            "python": """class Solution:
    def transpose(self, matrix: List[List[int]]) -> List[List[int]]:
        return [list(row) for row in zip(*matrix)]
""",
            "javascript": """var transpose = function(matrix) {
    return matrix[0].map((_, j) => matrix.map(row => row[j]));
};
""",
            "c": """int** transpose(int** matrix, int matrixSize, int* matrixColSize, int* returnSize, int** returnColumnSizes) {
    int rows = matrixColSize[0];
    int** result = malloc(sizeof(int*) * rows);
    *returnColumnSizes = malloc(sizeof(int) * rows);
    for (int j = 0; j < rows; j++) {
        result[j] = malloc(sizeof(int) * matrixSize);
        (*returnColumnSizes)[j] = matrixSize;
        for (int i = 0; i < matrixSize; i++) result[j][i] = matrix[i][j];
    }
    *returnSize = rows;
    return result;
}
""",
            "cpp": """class Solution {
public:
    vector<vector<int>> transpose(vector<vector<int>>& matrix) {
        vector<vector<int>> result(matrix[0].size(), vector<int>(matrix.size()));
        for (size_t i = 0; i < matrix.size(); i++)
            for (size_t j = 0; j < matrix[0].size(); j++) result[j][i] = matrix[i][j];
        return result;
    }
};
""",
            "java": """class Solution {
    public int[][] transpose(int[][] matrix) {
        int[][] result = new int[matrix[0].length][matrix.length];
        for (int i = 0; i < matrix.length; i++)
            for (int j = 0; j < matrix[0].length; j++) result[j][i] = matrix[i][j];
        return result;
    }
}
""",
        },
        [([[[1, 2, 3], [4, 5, 6]]], [[1, 4], [2, 5], [3, 6]]), ([[[7]]], [[7]]),
         ([[[1], [2], [3]]], [[1, 2, 3]])],
    ),
    SuiteProblem(
        "reverse_string_in_place",
        _sig("reverseString", [("s", "char[]")], "void"),
        {
            "python": """class Solution:
    def reverseString(self, s: List[str]) -> None:
        s.reverse()
""",
            "javascript": """var reverseString = function(s) {
    s.reverse();
};
""",
            "c": """void reverseString(char* s, int sSize) {
    for (int i = 0, j = sSize - 1; i < j; i++, j--) { char t = s[i]; s[i] = s[j]; s[j] = t; }
}
""",
            "cpp": """class Solution {
public:
    void reverseString(vector<char>& s) {
        reverse(s.begin(), s.end());
    }
};
""",
            "java": """class Solution {
    public void reverseString(char[] s) {
        for (int i = 0, j = s.length - 1; i < j; i++, j--) { char t = s[i]; s[i] = s[j]; s[j] = t; }
    }
}
""",
        },
        [([["h", "e", "l", "l", "o"]], ["o", "l", "l", "e", "h"]), ([[]], []),
         ([["\"", "\\", "\n", "a"]], ["a", "\n", "\\", "\""])],
    ),
    SuiteProblem(
        "join_words_unicode",
        _sig("joinWords", [("words", "string[]"), ("sep", "string")], "string"),
        {
            "python": """class Solution:
    def joinWords(self, words: List[str], sep: str) -> str:
        return sep.join(words)
""",
            "javascript": """var joinWords = function(words, sep) {
    return words.join(sep);
};
""",
            "c": """char* joinWords(char** words, int wordsSize, char* sep) {
    size_t total = 1;
    for (int i = 0; i < wordsSize; i++) total += strlen(words[i]) + strlen(sep);
    char* out = malloc(total);
    out[0] = 0;
    for (int i = 0; i < wordsSize; i++) { if (i) strcat(out, sep); strcat(out, words[i]); }
    return out;
}
""",
            "cpp": """class Solution {
public:
    string joinWords(vector<string>& words, string sep) {
        string out;
        for (size_t i = 0; i < words.size(); i++) { if (i) out += sep; out += words[i]; }
        return out;
    }
};
""",
            "java": """class Solution {
    public String joinWords(String[] words, String sep) {
        return String.join(sep, words);
    }
}
""",
        },
        [([["xin", "chào", "thế giới"], " "], "xin chào thế giới"), ([[], ","], ""),
         ([["a\"b", "c\\d", "tab\there"], "\n"], "a\"b\nc\\d\ntab\there"),
         ([["😀", "ồ"], "-"], "😀-ồ")],
    ),
    SuiteProblem(
        "average_double",
        _sig("average", [("values", "double[]")], "double"),
        {
            "python": """class Solution:
    def average(self, values: List[float]) -> float:
        return sum(values) / len(values)
""",
            "javascript": """var average = function(values) {
    return values.reduce((a, b) => a + b, 0) / values.length;
};
""",
            "c": """double average(double* values, int valuesSize) {
    double total = 0;
    for (int i = 0; i < valuesSize; i++) total += values[i];
    return total / valuesSize;
}
""",
            "cpp": """class Solution {
public:
    double average(vector<double>& values) {
        return accumulate(values.begin(), values.end(), 0.0) / values.size();
    }
};
""",
            "java": """class Solution {
    public double average(double[] values) {
        double total = 0;
        for (double v : values) total += v;
        return total / values.length;
    }
}
""",
        },
        [([[1, 2, 3, 4]], 2.5), ([[0.1, 0.2]], 0.15), ([[2, 2]], 2), ([[-1e10, 1e-10]], -4999999999.99999999995)],
    ),
    SuiteProblem(
        "is_palindrome_bool",
        _sig("isPalindrome", [("s", "string")], "bool"),
        {
            "python": """class Solution:
    def isPalindrome(self, s: str) -> bool:
        return s == s[::-1]
""",
            "javascript": """var isPalindrome = function(s) {
    return s === s.split("").reverse().join("");
};
""",
            "c": """bool isPalindrome(char* s) {
    int n = strlen(s);
    for (int i = 0; i < n / 2; i++) if (s[i] != s[n - 1 - i]) return false;
    return true;
}
""",
            "cpp": """class Solution {
public:
    bool isPalindrome(string s) {
        return equal(s.begin(), s.begin() + s.size() / 2, s.rbegin());
    }
};
""",
            "java": """class Solution {
    public boolean isPalindrome(String s) {
        return new StringBuilder(s).reverse().toString().equals(s);
    }
}
""",
        },
        [(["racecar"], True), (["ab"], False), ([""], True)],
    ),
    SuiteProblem(
        "sum_long",
        _sig("sumAll", [("values", "long[]"), ("extra", "long")], "long"),
        {
            "python": """class Solution:
    def sumAll(self, values: List[int], extra: int) -> int:
        return sum(values) + extra
""",
            "javascript": """var sumAll = function(values, extra) {
    return values.reduce((a, b) => a + b, extra);
};
""",
            "c": """long long sumAll(long long* values, int valuesSize, long long extra) {
    long long total = extra;
    for (int i = 0; i < valuesSize; i++) total += values[i];
    return total;
}
""",
            "cpp": """class Solution {
public:
    long long sumAll(vector<long long>& values, long long extra) {
        return accumulate(values.begin(), values.end(), extra);
    }
};
""",
            "java": """class Solution {
    public long sumAll(long[] values, long extra) {
        long total = extra;
        for (long v : values) total += v;
        return total;
    }
}
""",
        },
        [([[4000000000, 5000000000], 1], 9000000001), ([[], -9007199254740992], -9007199254740992),
         ([[9007199254740991], 0], 9007199254740991)],
    ),
    SuiteProblem(
        "first_unique_char",
        _sig("firstUnique", [("s", "string")], "char"),
        {
            "python": """class Solution:
    def firstUnique(self, s: str) -> str:
        counts = Counter(s)
        return next(c for c in s if counts[c] == 1)
""",
            "javascript": """var firstUnique = function(s) {
    for (const c of s) if (s.indexOf(c) === s.lastIndexOf(c)) return c;
};
""",
            "c": """char firstUnique(char* s) {
    int counts[256] = {0};
    for (char* p = s; *p; p++) counts[(unsigned char)*p]++;
    for (char* p = s; *p; p++) if (counts[(unsigned char)*p] == 1) return *p;
    return 0;
}
""",
            "cpp": """class Solution {
public:
    char firstUnique(string s) {
        map<char, int> counts;
        for (char c : s) counts[c]++;
        for (char c : s) if (counts[c] == 1) return c;
        return 0;
    }
};
""",
            "java": """class Solution {
    public char firstUnique(String s) {
        for (char c : s.toCharArray()) if (s.indexOf(c) == s.lastIndexOf(c)) return c;
        return 0;
    }
}
""",
        },
        [(["aabbcdd"], "c"), (["\"x\""], "x"), (["z"], "z")],
    ),
    SuiteProblem(
        "split_words",
        _sig("splitWords", [("text", "string")], "string[]"),
        {
            "python": """class Solution:
    def splitWords(self, text: str) -> List[str]:
        return text.split()
""",
            "javascript": """var splitWords = function(text) {
    return text.split(/\\s+/).filter(Boolean);
};
""",
            "c": """char** splitWords(char* text, int* returnSize) {
    char** out = malloc(sizeof(char*) * (strlen(text) + 1));
    *returnSize = 0;
    char* token = strtok(text, " ");
    while (token) { out[(*returnSize)++] = token; token = strtok(NULL, " "); }
    return out;
}
""",
            "cpp": """class Solution {
public:
    vector<string> splitWords(string text) {
        istringstream in(text);
        vector<string> out;
        string word;
        while (in >> word) out.push_back(word);
        return out;
    }
};
""",
            "java": """class Solution {
    public String[] splitWords(String text) {
        String trimmed = text.trim();
        return trimmed.isEmpty() ? new String[0] : trimmed.split("\\\\s+");
    }
}
""",
        },
        [(["  hello   world "], ["hello", "world"]), (["một hai ba"], ["một", "hai", "ba"]), (["   "], [])],
    ),
    SuiteProblem(
        "flip_grid_in_place",
        _sig("flipGrid", [("grid", "char[][]")], "void"),
        {
            "python": """class Solution:
    def flipGrid(self, grid: List[List[str]]) -> None:
        for row in grid:
            for j, c in enumerate(row):
                row[j] = "#" if c == "." else "."
""",
            "javascript": """var flipGrid = function(grid) {
    for (const row of grid) for (let j = 0; j < row.length; j++) row[j] = row[j] === "." ? "#" : ".";
};
""",
            "c": """void flipGrid(char** grid, int gridSize, int* gridColSize) {
    for (int i = 0; i < gridSize; i++)
        for (int j = 0; j < gridColSize[i]; j++) grid[i][j] = grid[i][j] == '.' ? '#' : '.';
}
""",
            "cpp": """class Solution {
public:
    void flipGrid(vector<vector<char>>& grid) {
        for (auto& row : grid) for (auto& c : row) c = c == '.' ? '#' : '.';
    }
};
""",
            "java": """class Solution {
    public void flipGrid(char[][] grid) {
        for (char[] row : grid) for (int j = 0; j < row.length; j++) row[j] = row[j] == '.' ? '#' : '.';
    }
}
""",
        },
        [([[[".", "#"], ["#"]]], [["#", "."], ["."]]), ([[]], [])],
    ),
    SuiteProblem(
        "invert_bool_matrix",
        _sig("invert", [("cells", "bool[][]"), ("flags", "bool[]")], "bool[][]"),
        {
            "python": """class Solution:
    def invert(self, cells: List[List[bool]], flags: List[bool]) -> List[List[bool]]:
        return [[not c for c in row] for row in cells] + [flags]
""",
            "javascript": """var invert = function(cells, flags) {
    return cells.map(row => row.map(c => !c)).concat([flags]);
};
""",
            "c": """bool** invert(bool** cells, int cellsSize, int* cellsColSize, bool* flags, int flagsSize, int* returnSize, int** returnColumnSizes) {
    bool** out = malloc(sizeof(bool*) * (cellsSize + 1));
    *returnColumnSizes = malloc(sizeof(int) * (cellsSize + 1));
    for (int i = 0; i < cellsSize; i++) {
        out[i] = malloc(sizeof(bool) * (cellsColSize[i] + 1));
        (*returnColumnSizes)[i] = cellsColSize[i];
        for (int j = 0; j < cellsColSize[i]; j++) out[i][j] = !cells[i][j];
    }
    out[cellsSize] = flags;
    (*returnColumnSizes)[cellsSize] = flagsSize;
    *returnSize = cellsSize + 1;
    return out;
}
""",
            "cpp": """class Solution {
public:
    vector<vector<bool>> invert(vector<vector<bool>>& cells, vector<bool>& flags) {
        vector<vector<bool>> out;
        for (auto& row : cells) { vector<bool> r; for (bool c : row) r.push_back(!c); out.push_back(r); }
        out.push_back(flags);
        return out;
    }
};
""",
            "java": """class Solution {
    public boolean[][] invert(boolean[][] cells, boolean[] flags) {
        boolean[][] out = new boolean[cells.length + 1][];
        for (int i = 0; i < cells.length; i++) {
            out[i] = new boolean[cells[i].length];
            for (int j = 0; j < cells[i].length; j++) out[i][j] = !cells[i][j];
        }
        out[cells.length] = flags;
        return out;
    }
}
""",
        },
        [([[[True, False], []], [True]], [[False, True], [], [True]]), ([[], []], [[]])],
    ),
    SuiteProblem(
        "sort_string_rows",
        _sig("sortRows", [("rows", "string[][]")], "string[][]"),
        {
            "python": """class Solution:
    def sortRows(self, rows: List[List[str]]) -> List[List[str]]:
        return [sorted(row) for row in rows]
""",
            "javascript": """var sortRows = function(rows) {
    return rows.map(row => row.slice().sort());
};
""",
            "c": """static int cmp(const void* a, const void* b) { return strcmp(*(char* const*)a, *(char* const*)b); }
char*** sortRows(char*** rows, int rowsSize, int* rowsColSize, int* returnSize, int** returnColumnSizes) {
    *returnColumnSizes = malloc(sizeof(int) * (rowsSize + 1));
    for (int i = 0; i < rowsSize; i++) {
        qsort(rows[i], rowsColSize[i], sizeof(char*), cmp);
        (*returnColumnSizes)[i] = rowsColSize[i];
    }
    *returnSize = rowsSize;
    return rows;
}
""",
            "cpp": """class Solution {
public:
    vector<vector<string>> sortRows(vector<vector<string>>& rows) {
        for (auto& row : rows) sort(row.begin(), row.end());
        return rows;
    }
};
""",
            "java": """class Solution {
    public String[][] sortRows(String[][] rows) {
        for (String[] row : rows) Arrays.sort(row);
        return rows;
    }
}
""",
        },
        [([[["b", "a"], [], ["z", "y", "x"]]], [["a", "b"], [], ["x", "y", "z"]])],
    ),
    SuiteProblem(
        "no_params",
        _sig("answer", [], "int"),
        {
            "python": "class Solution:\n    def answer(self) -> int:\n        return 42\n",
            "javascript": "var answer = function() {\n    return 42;\n};\n",
            "c": "int answer() {\n    return 42;\n}\n",
            "cpp": "class Solution {\npublic:\n    int answer() { return 42; }\n};\n",
            "java": "class Solution {\n    public int answer() { return 42; }\n}\n",
        },
        [([], 42)],
    ),
    SuiteProblem(
        "row_sums_double_matrix",
        _sig("rowSums", [("m", "double[][]"), ("scale", "long[][]")], "double[]"),
        {
            "python": """class Solution:
    def rowSums(self, m: List[List[float]], scale: List[List[int]]) -> List[float]:
        return [sum(row) * scale[0][0] for row in m]
""",
            "javascript": """var rowSums = function(m, scale) {
    return m.map(row => row.reduce((a, b) => a + b, 0) * scale[0][0]);
};
""",
            "c": """double* rowSums(double** m, int mSize, int* mColSize, long long** scale, int scaleSize, int* scaleColSize, int* returnSize) {
    double* out = malloc(sizeof(double) * (mSize + 1));
    for (int i = 0; i < mSize; i++) {
        out[i] = 0;
        for (int j = 0; j < mColSize[i]; j++) out[i] += m[i][j];
        out[i] *= scale[0][0];
    }
    *returnSize = mSize;
    return out;
}
""",
            "cpp": """class Solution {
public:
    vector<double> rowSums(vector<vector<double>>& m, vector<vector<long long>>& scale) {
        vector<double> out;
        for (auto& row : m) out.push_back(accumulate(row.begin(), row.end(), 0.0) * scale[0][0]);
        return out;
    }
};
""",
            "java": """class Solution {
    public double[] rowSums(double[][] m, long[][] scale) {
        double[] out = new double[m.length];
        for (int i = 0; i < m.length; i++) { for (double v : m[i]) out[i] += v; out[i] *= scale[0][0]; }
        return out;
    }
}
""",
        },
        [([[[1.5, 2.5], [], [-1]], [[2]]], [8.0, 0, -2.0])],
    ),
    SuiteProblem(
        "void_scalar_first_param",
        _sig("touch", [("x", "int"), ("log", "string[]")], "void"),
        {
            "python": "class Solution:\n    def touch(self, x: int, log: List[str]) -> None:\n        log.append('x')\n",
            "javascript": "var touch = function(x, log) {\n    log.push('x');\n};\n",
            "c": "void touch(int x, char** log, int logSize) {\n}\n",
            "cpp": "class Solution {\npublic:\n    void touch(int x, vector<string>& log) { log.push_back(\"x\"); }\n};\n",
            "java": "class Solution {\n    public void touch(int x, String[] log) {}\n}\n",
        },
        [([7, []], 7)],
    ),
    SuiteProblem(
        "void_no_params",
        _sig("noop", [], "void"),
        {
            "python": "class Solution:\n    def noop(self) -> None:\n        pass\n",
            "javascript": "var noop = function() {\n};\n",
            "c": "void noop() {\n}\n",
            "cpp": "class Solution {\npublic:\n    void noop() {}\n};\n",
            "java": "class Solution {\n    public void noop() {}\n}\n",
        },
        [([], None)],
    ),
    SuiteProblem(
        "any_dict_keys",
        _sig("check_dict_case", [("d", "any")], "bool"),
        {
            "python": """class Solution:
    def check_dict_case(self, d: Any) -> bool:
        if not d:
            return False
        keys = list(d)
        if not all(isinstance(k, str) for k in keys):
            return False
        return all(k.islower() for k in keys) or all(k.isupper() for k in keys)
""",
            "javascript": """var check_dict_case = function(d) {
    const keys = Object.keys(d);
    if (keys.length === 0) return false;
    return keys.every(k => k === k.toLowerCase() && k !== k.toUpperCase())
        || keys.every(k => k === k.toUpperCase() && k !== k.toLowerCase());
};
""",
        },
        [([{"a": "apple", "b": "banana"}], True), ([{"a": 1, "B": 2}], False), ([{}], False),
         ([{"STATE": "NC", "ZIP": "1"}], True)],
    ),
    SuiteProblem(
        "any_passthrough",
        _sig("wrap", [("value", "any"), ("count", "int")], "any[]"),
        {
            "python": "def wrap(value, count):\n    return [value] * count\n",
            "javascript": "function wrap(value, count) {\n    return Array(count).fill(value);\n}\n",
        },
        [([{"k": [1, None, "x"]}, 2], [{"k": [1, None, "x"]}, {"k": [1, None, "x"]}]), ([None, 1], [None])],
    ),
]
