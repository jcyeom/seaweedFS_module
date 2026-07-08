"""config: 캐시 / 원자적 저장 / 토큰 부트스트랩 / 검증."""

import pytest
from pydantic import ValidationError

from backend.models import AppConfig, AppConfigUpdate


def test_token_bootstrapped_and_persisted(iso):
    cfg = iso.load_config()
    assert cfg.api_token  # 자동 생성
    assert iso.CONFIG_PATH.exists()  # 디스크에 기록됨
    # 재로딩 시 동일 토큰 유지
    iso._cached = None
    assert iso.load_config().api_token == cfg.api_token


def test_load_config_cached_identity(iso):
    assert iso.load_config() is iso.load_config()


def test_update_config_persists_and_revalidates(iso):
    updated = iso.update_config(AppConfigUpdate(max_workers=8, timeout=10))
    assert updated.max_workers == 8 and updated.timeout == 10
    # 캐시도 갱신
    assert iso.load_config().max_workers == 8


def test_atomic_save_no_partial_file(iso):
    iso.update_config(AppConfigUpdate(filer_url="http://x:1"))
    text = iso.CONFIG_PATH.read_text("utf-8")
    # 완전한 JSON이어야 함
    import json
    data = json.loads(text)
    assert data["filer_url"] == "http://x:1"
    # 디렉터리에 config.json만 존재해야 함(임시파일 잔여 없음)
    names = {p.name for p in iso.CONFIG_PATH.parent.iterdir()}
    assert names == {iso.CONFIG_PATH.name}


def test_ge_constraint_rejects_zero():
    with pytest.raises(ValidationError):
        AppConfig(retry_count=0)
    with pytest.raises(ValidationError):
        AppConfig(max_workers=0)


def test_default_folders():
    assert AppConfig().folders == ["accept", "non_accept"]
