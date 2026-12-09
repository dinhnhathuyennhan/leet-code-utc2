"""Chữ ký, ngôn ngữ và starter code của một Problem (đọc từ cột ``problem.signature``).

Đề cũ chưa có chữ ký (tạo trước khi chuyển sang chấm theo chữ ký) vẫn xem được nhưng
không có ngôn ngữ/starter nào, và Run/Submit/preview trả 409 cho tới khi được import lại.
"""
from typing import Any

from app.core import config
from app.core.exceptions import ConflictError
from app.modules.submissions.judge0.signature.starter import generate_starters
from app.modules.submissions.judge0.signature.types import (
    Signature,
    parse_signature,
    supported_languages,
)

LEGACY_PROBLEM_MESSAGE = "Bài tập cần được import lại theo định dạng mới"


def problem_signature(problem: Any) -> Signature | None:
    raw = getattr(problem, "signature", None)
    return parse_signature(raw) if raw else None


def require_problem_signature(problem: Any) -> Signature:
    signature = problem_signature(problem)
    if signature is None:
        raise ConflictError(LEGACY_PROBLEM_MESSAGE)
    return signature


def signature_languages(signature: Signature | None) -> list[str]:
    """Ngôn ngữ chữ ký hỗ trợ, chỉ giữ ngôn ngữ đang bật trên server (``JUDGE_LANGUAGES``)."""
    if signature is None:
        return []
    return [language for language in supported_languages(signature) if language in config.LANGUAGES]


def signature_starter_codes(signature: Signature | None) -> dict[str, str]:
    if signature is None:
        return {}
    starters = generate_starters(signature)
    return {language: starters[language] for language in signature_languages(signature)}


def problem_languages(problem: Any) -> list[str]:
    return signature_languages(problem_signature(problem))


def problem_starter_codes(problem: Any) -> dict[str, str]:
    return signature_starter_codes(problem_signature(problem))
