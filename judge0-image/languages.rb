

# ----- Chấm Code: ngôn ngữ phiên bản mới (judge0-image/Dockerfile) -----
# Nối vào cuối db/languages/active.rb. Id 200+ để không trùng id có sẵn của Judge0 1.13.1.
@languages +=
[
  {
    id: 200,
    name: "Python (3.14.10)",
    is_archived: false,
    source_file: "script.py",
    run_cmd: "/usr/local/python-3.14.10/bin/python3 script.py"
  },
  {
    id: 201,
    name: "JavaScript (Node.js 24.23.0)",
    is_archived: false,
    source_file: "script.js",
    run_cmd: "/usr/local/node-24.23.0/bin/node script.js"
  },
  {
    id: 202,
    name: "C (GCC 14.4.0)",
    is_archived: false,
    source_file: "main.c",
    compile_cmd: "/usr/local/gcc-14.4.0/bin/gcc %s main.c -lm",
    run_cmd: "./a.out"
  },
  {
    id: 203,
    name: "C++ (GCC 14.4.0)",
    is_archived: false,
    source_file: "main.cpp",
    compile_cmd: "/usr/local/gcc-14.4.0/bin/g++ %s main.cpp",
    run_cmd: "LD_LIBRARY_PATH=/usr/local/gcc-14.4.0/lib64 ./a.out"
  },
  {
    id: 204,
    name: "Java (Eclipse Temurin 21.0.13.1)",
    is_archived: false,
    source_file: "Main.java",
    compile_cmd: "/usr/local/jdk-21/bin/javac %s Main.java",
    run_cmd: "/usr/local/jdk-21/bin/java Main"
  }
]
