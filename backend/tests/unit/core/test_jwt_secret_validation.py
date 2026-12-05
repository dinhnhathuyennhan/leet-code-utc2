"""Backend không được khởi động với JWT secret thiếu hoặc quá ngắn (dò offline được)."""

import pytest

from app.core.security import tokens


@pytest.mark.parametrize("secret", [None, "", "   ", "short-secret-19char", "x" * 31])
def test_rejects_missing_or_short_secret(monkeypatch, secret):
    monkeypatch.setattr(tokens, "JWT_SECRET_KEY", secret)

    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        tokens.validate_jwt_secret()


def test_accepts_long_secret(monkeypatch):
    monkeypatch.setattr(tokens, "JWT_SECRET_KEY", "x" * 32)

    tokens.validate_jwt_secret()
