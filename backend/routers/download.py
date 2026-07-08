"""다운로드 라우터."""

from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from ..auth import require_scope
from ..config import load_config
from ..models import DownloadRequest
from ..security import ValidationError, validate_download_dir, validate_folder
from ..services import seaweed_client
from ..services.task_manager import task_manager
from ._common import (
    checked_filename,
    checked_folder,
    content_disposition,
    passthrough_headers,
    to_http_error,
)

router = APIRouter(prefix="/api/download", tags=["download"])


@router.post("/start", dependencies=[Depends(require_scope("write"))])
async def start_download(body: DownloadRequest):
    cfg = load_config()
    try:
        validate_folder(cfg, body.remote_dir)
        local_dir = validate_download_dir(cfg, body.local_dir)
    except ValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))

    try:
        filenames = await seaweed_client.filenames_for_category(cfg, body.remote_dir, body.category)
    except httpx.HTTPError as e:
        raise to_http_error(e)

    task_id = task_manager.start_download(
        cfg, body.remote_dir, local_dir,
        body.category, body.skip_existing, filenames,
    )
    return {"task_id": task_id, "file_count": len(filenames)}


# ── 브라우저(클라이언트 PC)로 직접 다운로드 ──────────────────────────────────

@router.get("/zip", dependencies=[Depends(require_scope("read"))])
async def download_zip(
    remote_dir: str = Query("accept"),
    category: Optional[str] = Query(None),
):
    """카테고리(또는 전체) 파일을 ZIP으로 묶어 브라우저로 스트리밍."""
    cfg = load_config()
    checked_folder(cfg, remote_dir)
    try:
        filenames = await seaweed_client.filenames_for_category(cfg, remote_dir, category)
    except httpx.HTTPError as e:
        raise to_http_error(e)
    if not filenames:
        raise HTTPException(status_code=404, detail="다운로드할 파일이 없습니다.")
    if len(filenames) > seaweed_client.MAX_ZIP_FILES:
        raise HTTPException(
            status_code=400,
            detail=(
                f"ZIP 다운로드 파일 수({len(filenames)})가 한도"
                f"({seaweed_client.MAX_ZIP_FILES})를 초과합니다. 카테고리로 좁혀 주세요."
            ),
        )

    zip_name = f"{remote_dir}_{category or 'all'}.zip"
    return StreamingResponse(
        seaweed_client.stream_zip(cfg, remote_dir, filenames),
        media_type="application/zip",
        headers={"Content-Disposition": content_disposition(zip_name)},
    )


@router.get("/file/{folder}/{filename}", dependencies=[Depends(require_scope("read"))])
async def download_file(folder: str, filename: str, request: Request):
    """단일 파일을 브라우저로 스트리밍 다운로드(attachment). HTTP Range 지원."""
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
        raise to_http_error(
            httpx.HTTPStatusError("filer error", request=resp.request, response=resp)
        )
    headers = passthrough_headers(resp)
    headers["Content-Disposition"] = content_disposition(filename)
    return StreamingResponse(
        seaweed_client.stream_upstream_body(resp),
        status_code=resp.status_code,
        media_type=resp.headers.get("Content-Type") or "application/octet-stream",
        headers=headers,
    )


@router.get("/{task_id}/progress", dependencies=[Depends(require_scope("read"))])
async def download_progress(task_id: str):
    return StreamingResponse(
        task_manager.stream_progress(task_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/{task_id}/cancel", dependencies=[Depends(require_scope("write"))])
async def cancel_download(task_id: str):
    ok = task_manager.cancel(task_id)
    return {"cancelled": ok}
