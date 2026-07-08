"""공용 픽스처: 격리된 config, 캐시 리셋, 인증 TestClient."""

import pytest

FILER_URL = "http://filer.test:8888"


@pytest.fixture()
def iso(tmp_path, monkeypatch):
    """테스트마다 격리된 config.json 경로 + 모든 모듈 캐시 리셋."""
    from backend import config as config_mod
    from backend.services import seaweed_client

    monkeypatch.setattr(config_mod, "CONFIG_PATH", tmp_path / "config.json")
    config_mod._cached = None
    seaweed_client.invalidate_cache()
    seaweed_client._cache_locks.clear()
    yield config_mod
    config_mod._cached = None
    seaweed_client.invalidate_cache()
    seaweed_client._cache_locks.clear()


@pytest.fixture()
def cfg(iso):
    return iso.load_config()


@pytest.fixture()
def token(cfg):
    return cfg.api_token


@pytest.fixture()
def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def client(iso):
    from fastapi.testclient import TestClient
    from backend.main import app

    return TestClient(app)


@pytest.fixture()
def configured(iso, tmp_path):
    """filer_url + 경로 격리 base가 설정된 config를 반환."""
    from backend.models import AppConfigUpdate

    base = tmp_path / "data"
    base.mkdir()
    iso.update_config(AppConfigUpdate(
        filer_url=FILER_URL,
        download_base_dir=str(base),
        upload_base_dir=str(base),
    ))
    return iso.load_config(), str(base)
