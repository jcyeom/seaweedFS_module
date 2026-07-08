"""토큰 기반 인증 의존성."""

import secrets
from typing import Optional

from fastapi import HTTPException, Query, Request

from .config import load_config


def require_token(request: Request, token: Optional[str] = Query(None)) -> None:
    """`Authorization: Bearer <token>` 헤더 또는 `?token=` 쿼리로 인증.

    EventSource(SSE)는 헤더를 실을 수 없어 쿼리 파라미터도 허용한다.
    """
    cfg = load_config()
    expected = cfg.api_token
    if not expected:  # 토큰 미설정 시 인증 비활성(로컬 단독 호환) — 정상 경로에선 항상 생성됨
        return

    provided = token
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        provided = auth[len("Bearer "):].strip()

    if not provided or not secrets.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="인증이 필요합니다.")
