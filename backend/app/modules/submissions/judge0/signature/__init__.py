"""Chấm bài theo chữ ký hàm chung (signature) cho Python, JavaScript, C, C++, Java."""
from app.modules.submissions.judge0.signature.starter import generate_starter, generate_starters
from app.modules.submissions.judge0.signature.types import (
    ALL_LANGUAGES,
    Param,
    Signature,
    TypeSpec,
    parse_signature,
    parse_type,
    supported_languages,
    validate_testcase,
    validate_value,
)

__all__ = [
    "ALL_LANGUAGES",
    "Param",
    "Signature",
    "TypeSpec",
    "generate_starter",
    "generate_starters",
    "parse_signature",
    "parse_type",
    "supported_languages",
    "validate_testcase",
    "validate_value",
]
