"""경로/URL/폴더 검증 헬퍼."""

import os
from urllib.parse import urlparse

from .models import AppConfig


class ValidationError(ValueError):
    """검증 실패 (라우터에서 400으로 변환)."""


def resolve_within(base: str, candidate: str) -> str:
    """candidate가 base 하위 경로인지 검증하고 정규화된 절대경로를 반환.

    base가 비어 있으면 격리를 강제하지 않는다(로컬 단독 사용 호환).
    """
    cand_abs = os.path.realpath(candidate)
    if not base:
        return cand_abs
    base_abs = os.path.realpath(base)
    if cand_abs != base_abs and not cand_abs.startswith(base_abs + os.sep):
        raise ValidationError(f"경로가 허용된 기준 디렉터리({base}) 밖입니다: {candidate}")
    return cand_abs


def validate_download_dir(cfg: AppConfig, local_dir: str) -> str:
    return resolve_within(cfg.download_base_dir, local_dir)


def validate_upload_dir(cfg: AppConfig, local_dir: str) -> str:
    return resolve_within(cfg.upload_base_dir, local_dir)


def validate_folder(cfg: AppConfig, folder: str) -> str:
    if folder not in cfg.folders:
        raise ValidationError(f"허용되지 않은 폴더입니다: {folder}")
    return folder


def validate_filer_url(cfg: AppConfig, filer_url: str) -> str:
    """저장 시점의 filer_url 검증. 실패 시 ValidationError."""
    if not filer_url:
        raise ValidationError("filer_url이 비어 있습니다.")
    parsed = urlparse(filer_url)
    if parsed.scheme not in ("http", "https"):
        raise ValidationError("filer_url은 http/https scheme이어야 합니다.")
    if not parsed.hostname:
        raise ValidationError("filer_url에 호스트가 없습니다.")
    if cfg.allowed_filer_hosts and parsed.hostname not in cfg.allowed_filer_hosts:
        raise ValidationError(
            f"filer_url 호스트({parsed.hostname})가 허용 목록에 없습니다."
        )
    return filer_url
