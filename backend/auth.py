"""토큰/스코프 기반 인증 의존성."""

import hashlib
import secrets
from typing import Callable, Optional, Set

from fastapi import HTTPException, Query, Request

from .config import load_config
from .models import AppConfig

_ALL_SCOPES: Set[str] = {"read", "write", "admin"}


def _extract_token(request: Request, token: Optional[str]) -> Optional[str]:
    """`Authorization: Bearer <token>` 헤더 또는 `?token=` 쿼리에서 토큰 추출.

    EventSource(SSE)/브라우저 네이티브 다운로드는 헤더를 실을 수 없어 쿼리도 허용한다.
    """
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth[len("Bearer "):].strip()
    return token


def resolve_scopes(cfg: AppConfig, provided: str) -> Optional[Set[str]]:
    """제시된 토큰의 스코프 집합을 반환. 매칭 실패 시 None.

    마스터 `api_token`은 모든 스코프를 갖는다(하위호환). API 키는 sha256 해시로 비교.
    """
    if cfg.api_token and secrets.compare_digest(provided, cfg.api_token):
        return set(_ALL_SCOPES)
    provided_hash = hashlib.sha256(provided.encode("utf-8")).hexdigest()
    for key in cfg.api_keys:
        if secrets.compare_digest(provided_hash, key.token_sha256):
            return set(key.scopes)
    return None


def require_scope(scope: str) -> Callable[..., None]:
    """지정 스코프를 요구하는 FastAPI 의존성 팩토리."""

    def dependency(request: Request, token: Optional[str] = Query(None)) -> None:
        cfg = load_config()
        # 토큰/키가 하나도 설정되지 않은 경우 인증 비활성(로컬 단독 호환).
        if not cfg.api_token and not cfg.api_keys:
            return
        provided = _extract_token(request, token)
        scopes = resolve_scopes(cfg, provided) if provided else None
        if scopes is None:
            raise HTTPException(status_code=401, detail="인증이 필요합니다.")
        if scope not in scopes:
            raise HTTPException(status_code=403, detail="권한(스코프)이 부족합니다.")

    return dependency


def current_identity(request: Request, token: Optional[str] = Query(None)) -> str:
    """인증 주체 라벨(업로더 기록용). 마스터 토큰은 'master', 키는 라벨/ID."""
    cfg = load_config()
    provided = _extract_token(request, token)
    if not provided:
        return "anonymous"
    if cfg.api_token and secrets.compare_digest(provided, cfg.api_token):
        return "master"
    provided_hash = hashlib.sha256(provided.encode("utf-8")).hexdigest()
    for key in cfg.api_keys:
        if secrets.compare_digest(provided_hash, key.token_sha256):
            return key.label or key.id
    return "anonymous"


# 하위호환 별칭: 최소 read 스코프 요구.
require_token = require_scope("read")
