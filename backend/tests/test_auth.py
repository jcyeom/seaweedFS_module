"""auth: 스코프 해석 단위 테스트."""

import hashlib

from backend.auth import resolve_scopes
from backend.models import ApiKey, AppConfig


def _key(raw, scopes):
    return ApiKey(
        id="k1", label="reader",
        scopes=scopes,
        token_sha256=hashlib.sha256(raw.encode()).hexdigest(),
    )


def test_master_token_all_scopes():
    cfg = AppConfig(api_token="master-secret")
    assert resolve_scopes(cfg, "master-secret") == {"read", "write", "admin"}


def test_api_key_subset_scopes():
    cfg = AppConfig(api_token="master", api_keys=[_key("readkey", ["read"])])
    assert resolve_scopes(cfg, "readkey") == {"read"}


def test_unknown_token_none():
    cfg = AppConfig(api_token="master", api_keys=[_key("readkey", ["read"])])
    assert resolve_scopes(cfg, "nope") is None


def test_write_key():
    cfg = AppConfig(api_token="master", api_keys=[_key("wk", ["read", "write"])])
    assert resolve_scopes(cfg, "wk") == {"read", "write"}
