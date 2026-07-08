"""FastAPI 앱 엔트리포인트."""

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_redoc_html
from fastapi.staticfiles import StaticFiles

from .config import load_config
from .models import AppConfig
from .routers import browse, download, settings, upload
from .services import meta_store, seaweed_client

logger = logging.getLogger("seaweedfs_manager")

_static_dir = Path(__file__).resolve().parent / "static"


def _warn_insecure_defaults(cfg: AppConfig) -> None:
    """네트워크 노출 시 위험한 기본값(경로 격리/SSRF 방어 미설정)을 기동 시 경고."""
    if not cfg.download_base_dir or not cfg.upload_base_dir:
        logger.warning(
            "[security] download_base_dir/upload_base_dir가 비어 있어 경로 격리가 "
            "비활성입니다. 인증된 사용자가 서버의 임의 경로를 읽고 쓸 수 있습니다. "
            "네트워크에 노출하기 전에 config.json에서 기준 디렉터리를 설정하세요."
        )
    if not cfg.allowed_filer_hosts:
        logger.warning(
            "[security] allowed_filer_hosts가 비어 있어 filer_url 호스트 제한이 "
            "없습니다(SSRF 위험). 신뢰 가능한 filer 호스트를 허용목록에 지정하세요."
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = load_config()  # 토큰 생성/캐시 워밍업
    _warn_insecure_defaults(cfg)
    meta_store.init_db(meta_store.resolve_db_path(cfg))  # 메타 스토어 스키마 준비
    yield
    await seaweed_client.close_async_client()


app = FastAPI(title="SeaweedFS Manager", version="0.1.0", redoc_url=None, lifespan=lifespan)

# 로컬 정적 파일 서빙 (ReDoc JS 번들 등)
app.mount("/static", StaticFiles(directory=str(_static_dir)), name="static")


@app.get("/redoc", include_in_schema=False)
async def custom_redoc():
    return get_redoc_html(
        openapi_url=app.openapi_url,
        title=app.title + " - ReDoc",
        redoc_js_url="/static/redoc.standalone.js",
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=load_config().cors_origins,
    allow_methods=["GET", "POST", "PUT", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(settings.router)
app.include_router(browse.router)
app.include_router(upload.router)
app.include_router(download.router)

# 프론트엔드 빌드 결과물 서빙 (존재할 경우)
_frontend_dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if _frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=str(_frontend_dist), html=True), name="spa")


def run():
    import uvicorn

    host = os.environ.get("SWM_HOST", "0.0.0.0")
    port = int(os.environ.get("SWM_PORT", "8889"))
    reload = os.environ.get("SWM_RELOAD", "").lower() in ("1", "true", "yes")
    uvicorn.run("backend.main:app", host=host, port=port, reload=reload)


if __name__ == "__main__":
    run()
