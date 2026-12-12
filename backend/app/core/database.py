import os

from dotenv import load_dotenv
from sqlmodel import Session, create_engine

load_dotenv()

DATABASE_URL = (
    f"postgresql+psycopg://{os.getenv('DB_USER')}:{os.getenv('DB_PASSWORD')}"
    f"@{os.getenv('DB_SERVER')}:{os.getenv('DB_PORT')}/{os.getenv('DB_NAME')}"
)

DB_CONNECT_TIMEOUT_SECONDS = int(os.getenv("DB_CONNECT_TIMEOUT_SECONDS", "5"))


def db_connect_args() -> dict:
    """Tham số kết nối psycopg; DB_SSLMODE (vd `require` cho RDS) để trống thì giữ mặc định `prefer`."""
    args: dict = {"connect_timeout": DB_CONNECT_TIMEOUT_SECONDS}
    sslmode = os.getenv("DB_SSLMODE", "").strip()
    if sslmode:
        args["sslmode"] = sslmode
    return args


engine = create_engine(DATABASE_URL, connect_args=db_connect_args())


def get_session():
    with Session(engine) as session:
        yield session
