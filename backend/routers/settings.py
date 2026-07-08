"""설정 조회/수정 라우터."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException

from ..auth import require_token
from ..config import load_config, update_config
from ..models import AppConfig, AppConfigUpdate, ConnectionTestResult
from ..security import ValidationError, validate_category_regex, validate_filer_url
from ..services import seaweed_client

router = APIRouter(prefix="/api/settings", tags=["settings"], dependencies=[Depends(require_token)])

# api_token은 응답에 노출하지 않는다.
_HIDDEN = {"api_token"}


@router.get("", response_model=AppConfig, response_model_exclude=_HIDDEN)
async def get_settings():
    return load_config()


@router.put("", response_model=AppConfig, response_model_exclude=_HIDDEN)
async def put_settings(body: AppConfigUpdate):
    try:
        if body.filer_url is not None:
            validate_filer_url(load_config(), body.filer_url)
        if body.category_regex is not None:
            validate_category_regex(body.category_regex)
    except ValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return update_config(body)


@router.get("/folders", response_model=List[str])
async def get_folders():
    return load_config().folders


@router.get("/test", response_model=ConnectionTestResult)
async def test_connection():
    cfg = load_config()
    ok, info = await seaweed_client.test_connection(cfg)
    if ok:
        return ConnectionTestResult(ok=True, version=info)
    return ConnectionTestResult(ok=False, error=info)
