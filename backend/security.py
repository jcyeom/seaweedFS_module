"""경로/URL/폴더 검증 헬퍼."""

import os
import re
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


def validate_filename(filename: str) -> str:
    """단일 파일명 검증. 경로 구분자/상위 참조/널바이트를 거부.

    라우팅상 `{filename}`은 이미 단일 세그먼트지만, `..`/인코딩된 구분자로
    폴더 허용목록을 우회해 filer 상위 네임스페이스에 접근하는 것을 막는다.
    """
    if not filename or filename in (".", ".."):
        raise ValidationError(f"허용되지 않은 파일명입니다: {filename!r}")
    if "/" in filename or "\\" in filename or "\x00" in filename:
        raise ValidationError(f"파일명에 경로 구분자를 포함할 수 없습니다: {filename!r}")
    return filename


def validate_category_regex(pattern: str) -> str:
    """category_regex가 컴파일 가능한 정규식인지 저장 시점에 검증.

    잘못된 패턴이 디스크에 저장되면 이후 모든 browse 요청이 500으로 깨지고
    재시작으로도 복구되지 않으므로, 저장 전에 400으로 거부한다.
    """
    try:
        re.compile(pattern)
    except re.error as e:
        raise ValidationError(f"category_regex 정규식이 올바르지 않습니다: {e}")
    return pattern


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
