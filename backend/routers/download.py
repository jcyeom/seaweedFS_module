"""다운로드 라우터."""

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from ..auth import require_token
from ..config import load_config
from ..models import DownloadRequest
from ..security import ValidationError, validate_download_dir, validate_folder
from ..services import seaweed_client
from ..services.task_manager import task_manager
from ._common import to_http_error

router = APIRouter(prefix="/api/download", tags=["download"], dependencies=[Depends(require_token)])


@router.post("/start")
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


@router.get("/{task_id}/progress")
async def download_progress(task_id: str):
    return StreamingResponse(
        task_manager.stream_progress(task_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/{task_id}/cancel")
async def cancel_download(task_id: str):
    ok = task_manager.cancel(task_id)
    return {"cancelled": ok}
