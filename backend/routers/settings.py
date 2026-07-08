"""설정 조회/수정 + API 키 관리 라우터."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException

from ..auth import require_scope
from ..config import add_api_key, load_config, remove_api_key, update_config
from ..models import (
    ApiKeyCreate,
    ApiKeyCreated,
    ApiKeyInfo,
    AppConfig,
    AppConfigUpdate,
    ConnectionTestResult,
)
from ..security import ValidationError, validate_category_regex, validate_filer_url
from ..services import seaweed_client

router = APIRouter(prefix="/api/settings", tags=["settings"])

# api_token / api_keys(해시)는 응답에 노출하지 않는다.
_HIDDEN = {"api_token", "api_keys"}


@router.get("", response_model=AppConfig, response_model_exclude=_HIDDEN,
            dependencies=[Depends(require_scope("read"))])
async def get_settings():
    return load_config()


@router.put("", response_model=AppConfig, response_model_exclude=_HIDDEN,
            dependencies=[Depends(require_scope("admin"))])
async def put_settings(body: AppConfigUpdate):
    try:
        if body.filer_url is not None:
            validate_filer_url(load_config(), body.filer_url)
        if body.category_regex is not None:
            validate_category_regex(body.category_regex)
    except ValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return update_config(body)


@router.get("/folders", response_model=List[str],
            dependencies=[Depends(require_scope("read"))])
async def get_folders():
    return load_config().folders


@router.get("/test", response_model=ConnectionTestResult,
            dependencies=[Depends(require_scope("read"))])
async def test_connection():
    cfg = load_config()
    ok, info = await seaweed_client.test_connection(cfg)
    if ok:
        return ConnectionTestResult(ok=True, version=info)
    return ConnectionTestResult(ok=False, error=info)


# ── API 키 관리 (admin) ──────────────────────────────────────────────────────

@router.post("/keys", response_model=ApiKeyCreated,
             dependencies=[Depends(require_scope("admin"))])
async def create_key(body: ApiKeyCreate):
    key, raw = add_api_key(body.label, body.scopes)
    return ApiKeyCreated(
        id=key.id, label=key.label, scopes=key.scopes, created_at=key.created_at, token=raw
    )


@router.get("/keys", response_model=List[ApiKeyInfo],
            dependencies=[Depends(require_scope("admin"))])
async def list_keys():
    return [
        ApiKeyInfo(id=k.id, label=k.label, scopes=k.scopes, created_at=k.created_at)
        for k in load_config().api_keys
    ]


@router.delete("/keys/{key_id}", dependencies=[Depends(require_scope("admin"))])
async def delete_key(key_id: str):
    if not remove_api_key(key_id):
        raise HTTPException(status_code=404, detail="키를 찾을 수 없습니다.")
    return {"deleted": True}
