from app.core import database


def test_sslmode_is_left_to_psycopg_default_when_unset(monkeypatch):
    monkeypatch.delenv("DB_SSLMODE", raising=False)

    args = database.db_connect_args()

    assert "sslmode" not in args
    assert args["connect_timeout"] == database.DB_CONNECT_TIMEOUT_SECONDS


def test_sslmode_from_env_is_passed_to_psycopg(monkeypatch):
    monkeypatch.setenv("DB_SSLMODE", " require ")

    assert database.db_connect_args()["sslmode"] == "require"


def test_blank_sslmode_is_ignored(monkeypatch):
    monkeypatch.setenv("DB_SSLMODE", "   ")

    assert "sslmode" not in database.db_connect_args()
