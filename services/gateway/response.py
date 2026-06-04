from fastapi.responses import JSONResponse
from typing import Any


def ok(data: Any = None, message: str = "success") -> JSONResponse:
    return JSONResponse({"code": 0, "message": message, "data": data})


def err(code: int, message: str, status_code: int = 400) -> JSONResponse:
    return JSONResponse(
        {"code": code, "message": message, "data": None},
        status_code=status_code,
    )
