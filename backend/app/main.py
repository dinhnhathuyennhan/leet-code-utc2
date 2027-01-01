import os
import logging
import sys
import time
import asyncio
from contextlib import asynccontextmanager

from dotenv import load_dotenv

load_dotenv()
from app.modules.submissions.judge0.grading_queue import start as start_grading  # noqa: E402
from app.modules.submissions.judge0.grading_queue import stop as stop_grading  # noqa: E402
from app.modules.exams.sweeper import start as start_exam_sweeper  # noqa: E402
from app.modules.exams.sweeper import stop as stop_exam_sweeper  # noqa: E402
app_logger = logging.getLogger("app")
app_logger.setLevel(os.getenv("APP_LOG_LEVEL", "INFO").upper())
app_logger.propagate = False
if not any(getattr(handler, "_cham_code_console", False) for handler in app_logger.handlers):
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler._cham_code_console = True
    console_handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    app_logger.addHandler(console_handler)

from fastapi import FastAPI  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402

from app.core.exception_handlers import register_exception_handlers  # noqa: E402
from app.core.security.tokens import validate_jwt_secret  # noqa: E402

from app.api.router import api_router  # noqa: E402


@asynccontextmanager
async def lifespan(app: FastAPI):
    validate_jwt_secret()
    startup_started_at = time.monotonic()
    try:
        #queue recovery use synchronous SQLAlchemy sessions.
        grading_started_at = time.monotonic()
        app_logger.info("Application startup: starting grading queue recovery")
        await asyncio.to_thread(start_grading)
        app_logger.info(
            "Application startup: grading queue recovery finished in %.2fs",
            time.monotonic() - grading_started_at,
        )
        # Chốt lượt thi hết giờ mà client không gửi nộp (trình duyệt sập, mất mạng)
        start_exam_sweeper()
        app_logger.info(
            "Application startup tasks complete in %.2fs",
            time.monotonic() - startup_started_at,
        )
        yield
    except Exception:
        app_logger.exception("Application startup failed")
        raise
    finally:
        app_logger.info("Application shutdown: stopping grading queue")
        stop_exam_sweeper()
        stop_grading()


from app.core import config as app_config  # noqa: E402

app = FastAPI(
    lifespan=lifespan,
    # Tắt Swagger/OpenAPI khi API_DOCS_ENABLED=false (production)
    docs_url="/docs" if app_config.API_DOCS_ENABLED else None,
    redoc_url="/redoc" if app_config.API_DOCS_ENABLED else None,
    openapi_url="/openapi.json" if app_config.API_DOCS_ENABLED else None,
)

configured_frontend_url = os.getenv("FRONTEND_URL", "")
frontend_origins = {
    origin.strip()
    for origin in configured_frontend_url.split(",")
    if origin.strip()
}
frontend_origins.update(
    {
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    }
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(frontend_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)

register_exception_handlers(app)


@app.get("/")
def health_check():
    return {"status": "ok"}
