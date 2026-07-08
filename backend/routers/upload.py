"""업로드 라우터."""

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from ..auth import current_identity, require_scope
from ..config import load_config
from ..models import UploadRequest
from ..security import ValidationError, validate_folder, validate_upload_dir
from ..services.task_manager import task_manager

router = APIRouter(prefix="/api/upload", tags=["upload"])


@router.post("/start", dependencies=[Depends(require_scope("write"))])
async def start_upload(body: UploadRequest, request: Request):
    cfg = load_config()
    try:
        validate_folder(cfg, body.remote_dir)
        local_dir = validate_upload_dir(cfg, body.local_dir)
    except ValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))
    uploaded_by = current_identity(request)
    task_id = task_manager.start_upload(
        cfg, local_dir, body.remote_dir, body.pattern, uploaded_by
    )
    return {"task_id": task_id}


@router.get("/{task_id}/progress", dependencies=[Depends(require_scope("read"))])
async def upload_progress(task_id: str):
    return StreamingResponse(
        task_manager.stream_progress(task_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/{task_id}/cancel", dependencies=[Depends(require_scope("write"))])
async def cancel_upload(task_id: str):
    ok = task_manager.cancel(task_id)
    return {"cancelled": ok}
