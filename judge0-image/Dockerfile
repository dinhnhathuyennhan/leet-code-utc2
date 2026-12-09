# Image Judge0 1.13.1 kèm trình biên dịch / thông dịch phiên bản mới cho Chấm Code.
#
# Judge0 CE 1.13.1 là bản phát hành cuối, chỉ có Python 3.8, Node 12, GCC 9.2, OpenJDK 13.
# Image này giữ nguyên Judge0 (API, isolate, các ngôn ngữ cũ) và cài thêm:
#   Python 3.14, Node.js 24 LTS, GCC 14 (C/C++), Eclipse Temurin JDK 21 LTS
# rồi đăng ký chúng thành ngôn ngữ mới (id 200-204, xem languages.rb). Các id cũ (50, 54,
# 62, 63, 71) vẫn còn, nên đổi qua lại chỉ cần sửa JUDGE_LANGUAGES ở backend.
#
# Build (từ gốc repo):  docker build -t cham-code/judge0:1.13.1-langs2026 judge0-image
# Mọi gói tải qua HTTPS từ nguồn chính thức và kiểm tra sha256.
# Base là Debian 10 (glibc 2.28): Node 24 và JDK 21 chạy được bản nhị phân chính thức;
# Python và GCC build từ mã nguồn bằng gcc của hệ thống.

ARG JUDGE0_IMAGE=judge0/judge0:1.13.1
# Số luồng make. Docker Desktop mặc định 8 GB RAM: build GCC với 12 luồng làm BuildKit hết bộ nhớ.
ARG BUILD_JOBS=4

# ---------- GCC 14 (C, C++) ----------
# --disable-libsanitizer: binutils 2.31 của Debian 10 không link được libhwasan; chấm bài không
# dùng sanitizer.
FROM ${JUDGE0_IMAGE} AS gcc
USER root
ARG BUILD_JOBS
ARG GCC_VERSION=14.4.0
ARG GCC_SHA256=752b6f567beac83159c77a7680b1316bdd784738bff9a9d070112c09da90f6d9
WORKDIR /build
RUN curl -fsSL -o gcc.tar.xz https://ftp.gnu.org/gnu/gcc/gcc-${GCC_VERSION}/gcc-${GCC_VERSION}.tar.xz \
    && echo "${GCC_SHA256}  gcc.tar.xz" | sha256sum -c - \
    && tar -xf gcc.tar.xz && rm gcc.tar.xz \
    && cd gcc-${GCC_VERSION} && ./contrib/download_prerequisites \
    && mkdir /build/obj && cd /build/obj \
    && /build/gcc-${GCC_VERSION}/configure --prefix=/usr/local/gcc-${GCC_VERSION} \
        --enable-languages=c,c++ --disable-multilib --disable-bootstrap --disable-nls \
        --disable-libsanitizer \
    && make -j"${BUILD_JOBS}" && make install-strip \
    && rm -rf /build

# ---------- Python 3.14 ----------
FROM ${JUDGE0_IMAGE} AS python
USER root
ARG BUILD_JOBS
ARG PYTHON_VERSION=3.14.10
ARG PYTHON_SHA256=de414a57119abef52784d8993e341d53aed635fc2b05c2607d9f98a2c5b72032
WORKDIR /build
RUN curl -fsSL -o python.tar.xz https://www.python.org/ftp/python/${PYTHON_VERSION}/Python-${PYTHON_VERSION}.tar.xz \
    && echo "${PYTHON_SHA256}  python.tar.xz" | sha256sum -c - \
    && tar -xf python.tar.xz && rm python.tar.xz \
    && cd Python-${PYTHON_VERSION} \
    # PGO: trình thông dịch nhanh hơn khoảng 10%, đáng với thời gian build thêm.
    && ./configure --prefix=/usr/local/python-${PYTHON_VERSION} --enable-optimizations --without-ensurepip \
    && make -j"${BUILD_JOBS}" && make install \
    && rm -rf /build /usr/local/python-${PYTHON_VERSION}/lib/python3.14/test

# ---------- Node.js 24 LTS ----------
FROM ${JUDGE0_IMAGE} AS node
USER root
ARG NODE_VERSION=24.23.0
ARG NODE_SHA256=2fc22187ff0f84142061112bb34fa8e1f5161172f0735b8aa98ba45917fa2369
RUN curl -fsSL -o /tmp/node.tar.xz https://nodejs.org/dist/v${NODE_VERSION}/node-v${NODE_VERSION}-linux-x64.tar.xz \
    && echo "${NODE_SHA256}  /tmp/node.tar.xz" | sha256sum -c - \
    && mkdir /usr/local/node-${NODE_VERSION} \
    && tar -xf /tmp/node.tar.xz -C /usr/local/node-${NODE_VERSION} --strip-components=1 \
    && rm /tmp/node.tar.xz

# ---------- Eclipse Temurin JDK 21 LTS ----------
FROM ${JUDGE0_IMAGE} AS jdk
USER root
ARG JDK_URL=https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/OpenJDK21U-jdk_x64_linux_hotspot_21.0.13.1_2.tar.gz
ARG JDK_SHA256=bb8a93f9ae6e7a693b2b721e85dbeff26ae1a77447985a8d7afcdd9c7cf6222e
RUN curl -fsSL -o /tmp/jdk.tar.gz "${JDK_URL}" \
    && echo "${JDK_SHA256}  /tmp/jdk.tar.gz" | sha256sum -c - \
    && mkdir /usr/local/jdk-21 \
    && tar -xf /tmp/jdk.tar.gz -C /usr/local/jdk-21 --strip-components=1 \
    && rm /tmp/jdk.tar.gz

# ---------- Image chạy ----------
FROM ${JUDGE0_IMAGE}
USER root
COPY --from=gcc /usr/local/gcc-14.4.0 /usr/local/gcc-14.4.0
COPY --from=python /usr/local/python-3.14.10 /usr/local/python-3.14.10
COPY --from=node /usr/local/node-24.23.0 /usr/local/node-24.23.0
COPY --from=jdk /usr/local/jdk-21 /usr/local/jdk-21
COPY languages.rb /tmp/cham-code-languages.rb
# Judge0 nạp lại bảng ngôn ngữ từ db/languages/*.rb mỗi lần server khởi động (rails db:seed).
RUN cat /tmp/cham-code-languages.rb >> /api/db/languages/active.rb \
    && rm /tmp/cham-code-languages.rb \
    && /usr/local/gcc-14.4.0/bin/gcc --version | head -1 \
    && /usr/local/python-3.14.10/bin/python3 --version \
    && /usr/local/node-24.23.0/bin/node --version \
    && /usr/local/jdk-21/bin/java -version
# Precompiled header cho <bits/stdc++.h> (driver C++ include nó ở dòng đầu): biên dịch
# bits/stdc++.h mất 4-8 giây mỗi bài, PCH bỏ được phần này. GCC chọn biến thể trong thư mục
# .gch khớp đúng cờ biên dịch (-std, -O); cờ khác thì GCC bỏ qua PCH và biên dịch như thường.
# Giữ khớp compiler_options của "cpp" trong backend/app/core/config.py.
RUN cd /usr/local/gcc-14.4.0/include/c++/14.4.0/x86_64-pc-linux-gnu/bits \
    && mkdir stdc++.h.gch \
    && for flags in "-std=c++20 -O2" "-std=c++17 -O2" "-std=c++20" "-std=c++17"; do \
         name=$(echo "$flags" | tr -d ' =+-'); \
         /usr/local/gcc-14.4.0/bin/g++ $flags -x c++-header stdc++.h -o stdc++.h.gch/$name.gch || exit 1; \
       done \
    && ls -la stdc++.h.gch
USER judge0
