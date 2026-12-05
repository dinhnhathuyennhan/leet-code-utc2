"""Test cấu hình giới hạn bộ nhớ của từng ngôn ngữ khi gửi lên Judge0.

Bối cảnh: JVM cần reserve code cache + metaspace (~245 MB) trước khi chạy.
Nếu để mặc định của Judge0 (128 MB) thì Java luôn NZEC với thông điệp
"Could not reserve enough space for code cache" — tức là ngôn ngữ Java được
hiện trong danh sách lựa chọn nhưng thực tế KHÔNG chấm được.
"""

from app.core import config

# Kiểm tra giá trị mặc định của code, không đọc JUDGE_LANGUAGES trong .env của máy dev
# (mỗi máy có thể đặt trần Judge0 khác nhau, CI không có .env).
DEFAULT_LANGUAGES = config.parse_languages(None)


def test_java_memory_limit_fits_jvm_and_judge0_conf_max():
    """Java cần memory_limit đủ lớn cho JVM (không dùng mặc định 128 MB của Judge0),
    nhưng không vượt trần MAX_MEMORY_LIMIT của judge0.conf (6.144.000 KB)."""
    assert DEFAULT_LANGUAGES["java"].memory_limit_kb == 6_144_000


def test_every_language_maps_to_a_judge0_id():
    for name, language in DEFAULT_LANGUAGES.items():
        assert language.judge0_id > 0, name


def test_unsupported_language_in_env_is_ignored_not_fatal():
    """Go đã bị loại bỏ: .env cũ còn khai báo `go` thì bỏ qua, backend vẫn khởi động."""
    from app.core.config import SUPPORTED_LANGUAGES, parse_languages

    languages = parse_languages('{"java":{"memory_limit_kb":1},"go":{"judge0_id":60}}')

    assert "go" not in languages
    assert "go" not in SUPPORTED_LANGUAGES
    assert set(languages) == {"python", "javascript", "c", "cpp", "java"}
    assert languages["java"].memory_limit_kb == 1
