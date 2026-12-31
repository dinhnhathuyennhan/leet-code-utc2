from typing import Annotated

from fastapi import Path
from pydantic import BaseModel

# Cột ``INTEGER`` của PostgreSQL: số lớn hơn làm truy vấn lỗi NumericValueOutOfRange (500)
MAX_DB_INT = 2_147_483_647

# Id trên đường dẫn. Chỉ giới hạn trên, để id 0 hoặc âm vẫn nhận 404 như id không tồn tại.
PathId = Annotated[int, Path(le=MAX_DB_INT)]


class ErrorResponse(BaseModel):
    error_code: str
    message: str
