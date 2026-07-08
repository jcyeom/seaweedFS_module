"""라우터 공용 헬퍼."""

import httpx
from fastapi import HTTPException


def to_http_error(e: httpx.HTTPError) -> HTTPException:
    """상류 filer 오류를 적절한 HTTP 상태로 변환 (예외를 500으로 흘리지 않음)."""
    if isinstance(e, httpx.HTTPStatusError):
        return HTTPException(status_code=e.response.status_code, detail="Filer 요청 실패")
    return HTTPException(status_code=502, detail=str(e))
