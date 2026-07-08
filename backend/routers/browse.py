"""파일 목록 조회 / 이미지 프록시 라우터."""

from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from ..auth import require_token
from ..config import load_config
from ..models import AppConfig, FileListResponse, StatsResponse
from ..security import ValidationError, validate_folder
from ..services import seaweed_client
from ._common import to_http_error

router = APIRouter(prefix="/api/browse", tags=["browse"], dependencies=[Depends(require_token)])


def _checked_folder(cfg: AppConfig, folder: str) -> str:
    try:
        return validate_folder(cfg, folder)
    except ValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{folder}", response_model=FileListResponse)
async def list_files(
    folder: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=1000),
    category: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
):
    cfg = load_config()
    _checked_folder(cfg, folder)
    try:
        files, total = await seaweed_client.list_files(cfg, folder, page, page_size, category, search)
    except httpx.HTTPError as e:
        raise to_http_error(e)
    return FileListResponse(folder=folder, total=total, page=page, page_size=page_size, files=files)


@router.get("/{folder}/stats", response_model=StatsResponse)
async def get_stats(folder: str):
    cfg = load_config()
    _checked_folder(cfg, folder)
    try:
        total, categories = await seaweed_client.get_stats(cfg, folder)
    except httpx.HTTPError as e:
        raise to_http_error(e)
    return StatsResponse(folder=folder, total=total, categories=categories)


@router.get("/{folder}/preview/{filename}")
async def preview_image(folder: str, filename: str):
    cfg = load_config()
    _checked_folder(cfg, folder)
    try:
        content, content_type = await seaweed_client.proxy_image(cfg, folder, filename)
    except httpx.HTTPError as e:
        raise to_http_error(e)
    return Response(content=content, media_type=content_type)
