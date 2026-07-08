"""config.json 읽기/쓰기 (인메모리 캐시 + 스레드 안전 + 원자적 저장)."""

import hashlib
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Optional, Tuple
from uuid import uuid4

from .models import ApiKey, AppConfig, AppConfigUpdate

CONFIG_PATH = Path(
    os.environ.get("SWM_CONFIG_PATH", Path(__file__).resolve().parent.parent / "config.json")
)

_lock = threading.RLock()
_cached: Optional[AppConfig] = None


def _read_from_disk() -> AppConfig:
    if CONFIG_PATH.exists():
        return AppConfig.model_validate_json(CONFIG_PATH.read_text("utf-8"))
    return AppConfig()


def _write_to_disk(cfg: AppConfig) -> None:
    """임시파일 write 후 os.replace로 원자적 교체."""
    tmp = CONFIG_PATH.with_suffix(CONFIG_PATH.suffix + f".tmp.{os.getpid()}")
    tmp.write_text(cfg.model_dump_json(indent=2), "utf-8")
    os.replace(tmp, CONFIG_PATH)


def _ensure_token(cfg: AppConfig) -> bool:
    """api_token이 없으면 생성. 변경되면 True."""
    if not cfg.api_token:
        cfg.api_token = secrets.token_urlsafe(32)
        return True
    return False


def load_config() -> AppConfig:
    """캐시된 설정을 반환(디스크 재파싱 없음). 최초 1회만 디스크에서 로드."""
    global _cached
    if _cached is not None:
        return _cached
    with _lock:
        if _cached is None:
            cfg = _read_from_disk()
            if _ensure_token(cfg):
                _write_to_disk(cfg)
                print(f"[config] 생성된 API 토큰: {cfg.api_token}")
            _cached = cfg
    return _cached


def save_config(cfg: AppConfig) -> None:
    global _cached
    with _lock:
        _write_to_disk(cfg)
        _cached = cfg


def update_config(update: AppConfigUpdate) -> AppConfig:
    global _cached
    with _lock:
        cfg = load_config()
        data = cfg.model_dump()
        for k, v in update.model_dump(exclude_none=True).items():
            data[k] = v
        new_cfg = AppConfig(**data)  # Field(ge=1) 등 검증 재실행
        _write_to_disk(new_cfg)
        _cached = new_cfg
        return new_cfg


def add_api_key(label: str, scopes: list) -> Tuple[ApiKey, str]:
    """새 API 키 생성. (ApiKey 메타, 원문 토큰)을 반환. 원문은 이때만 노출된다."""
    global _cached
    with _lock:
        cfg = load_config()
        raw = secrets.token_urlsafe(32)
        key = ApiKey(
            id=uuid4().hex,
            label=label,
            scopes=scopes,
            token_sha256=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
            created_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        )
        data = cfg.model_dump()
        data["api_keys"] = [*cfg.api_keys, key]
        new_cfg = AppConfig(**data)
        _write_to_disk(new_cfg)
        _cached = new_cfg
        return key, raw


def remove_api_key(key_id: str) -> bool:
    """key_id에 해당하는 API 키 폐기. 제거되면 True."""
    global _cached
    with _lock:
        cfg = load_config()
        remaining = [k for k in cfg.api_keys if k.id != key_id]
        if len(remaining) == len(cfg.api_keys):
            return False
        data = cfg.model_dump()
        data["api_keys"] = remaining
        new_cfg = AppConfig(**data)
        _write_to_disk(new_cfg)
        _cached = new_cfg
        return True
