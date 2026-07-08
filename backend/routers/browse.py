"""파일 목록 조회 / 이미지 프록시 / 태그 라우터."""

import asyncio
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse

from ..auth import require_scope
from ..config import load_config
from ..models import FileListResponse, StatsResponse, TagUpdate
from ..services import meta_store, seaweed_client
from ._common import checked_filename, checked_folder, passthrough_headers, to_http_error

router = APIRouter(
    prefix="/api/browse", tags=["browse"], dependencies=[Depends(require_scope("read"))]
)


@router.get("/{folder}", response_model=FileListResponse)
async def list_files(
    folder: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=1000),
    category: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    tag: Optional[str] = Query(None),
):
    cfg = load_config()
    checked_folder(cfg, folder)
    try:
        files, total = await seaweed_client.list_files(
            cfg, folder, page, page_size, category, search, tag
        )
    except httpx.HTTPError as e:
        raise to_http_error(e)
    return FileListResponse(folder=folder, total=total, page=page, page_size=page_size, files=files)


@router.get("/{folder}/stats", response_model=StatsResponse)
async def get_stats(folder: str):
    cfg = load_config()
    checked_folder(cfg, folder)
    try:
        total, categories = await seaweed_client.get_stats(cfg, folder)
    except httpx.HTTPError as e:
        raise to_http_error(e)
    return StatsResponse(folder=folder, total=total, categories=categories)


@router.get("/{folder}/preview/{filename}")
async def preview_image(folder: str, filename: str, request: Request):
    cfg = load_config()
    checked_folder(cfg, folder)
    checked_filename(filename)
    try:
        resp = await seaweed_client.open_upstream(
            cfg, folder, filename, request.headers.get("range")
        )
    except httpx.HTTPError as e:
        raise to_http_error(e)
    if resp.status_code >= 400:
        await resp.aclose()
        raise to_http_error(httpx.HTTPStatusError("filer error", request=resp.request, response=resp))
    return StreamingResponse(
        seaweed_client.stream_upstream_body(resp),
        status_code=resp.status_code,
        media_type=resp.headers.get("Content-Type") or "application/octet-stream",
        headers=passthrough_headers(resp),
    )


@router.put("/{folder}/{filename}/tags", dependencies=[Depends(require_scope("write"))])
async def set_tags(folder: str, filename: str, body: TagUpdate):
    cfg = load_config()
    checked_folder(cfg, folder)
    checked_filename(filename)
    tags = await asyncio.to_thread(meta_store.set_tags, folder, filename, body.tags)
    return {"folder": folder, "name": filename, "tags": tags}
