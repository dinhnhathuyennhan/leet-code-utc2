from typing import Annotated

from fastapi import Path
from pydantic import BaseModel

# Khoảng của cột ``INTEGER`` PostgreSQL: số nằm ngoài làm truy vấn lỗi NumericValueOutOfRange (500)
MIN_DB_INT = -2_147_483_648
MAX_DB_INT = 2_147_483_647

# Id trên đường dẫn. Id 0 hoặc âm trong khoảng vẫn nhận 404 như id không tồn tại.
PathId = Annotated[int, Path(ge=MIN_DB_INT, le=MAX_DB_INT)]


class ErrorResponse(BaseModel):
    error_code: str
    message: str
