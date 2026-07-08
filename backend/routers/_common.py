"""라우터 공용 헬퍼."""

from typing import Dict

from urllib.parse import quote

import httpx
from fastapi import HTTPException

from ..models import AppConfig
from ..security import (
    ValidationError,
    validate_filename,
    validate_folder,
)

# 스트리밍 프록시에서 클라이언트로 전달할 상류 헤더(이어받기/캐시 관련).
_PASSTHROUGH = ("content-length", "accept-ranges", "content-range", "last-modified", "etag")


def to_http_error(e: httpx.HTTPError) -> HTTPException:
    """상류 filer 오류를 적절한 HTTP 상태로 변환 (예외를 500으로 흘리지 않음)."""
    if isinstance(e, httpx.HTTPStatusError):
        return HTTPException(status_code=e.response.status_code, detail="Filer 요청 실패")
    return HTTPException(status_code=502, detail=str(e))


def checked_folder(cfg: AppConfig, folder: str) -> str:
    """폴더 허용목록 검증 후 폴더명 반환. 실패 시 400."""
    try:
        return validate_folder(cfg, folder)
    except ValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))


def checked_filename(filename: str) -> str:
    """파일명(경로 구분자/상위 참조 금지) 검증 후 반환. 실패 시 400."""
    try:
        return validate_filename(filename)
    except ValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))


def passthrough_headers(resp: httpx.Response) -> Dict[str, str]:
    """상류 응답에서 이어받기/캐시 관련 헤더만 추려 반환(Content-Type은 media_type로 별도 처리)."""
    out: Dict[str, str] = {}
    for name in _PASSTHROUGH:
        value = resp.headers.get(name)
        if value is not None:
            out[name] = value
    return out


def content_disposition(filename: str) -> str:
    """RFC 5987/6266 안전한 attachment Content-Disposition 헤더 값.

    비-ASCII(예: 한글) 파일명이 latin-1 헤더 인코딩에서 500을 일으키는 문제와,
    따옴표가 포함된 파일명이 헤더를 깨뜨리는 문제를 함께 방지한다.
    """
    ascii_fallback = filename.encode("ascii", "replace").decode("ascii").replace('"', "_")
    quoted = quote(filename, safe="")
    return f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{quoted}"
