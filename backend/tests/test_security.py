"""security: 경로 격리 / 폴더 / filer_url 검증."""

import pytest

from backend.models import AppConfig
from backend.security import (
    ValidationError,
    resolve_within,
    validate_category_regex,
    validate_filename,
    validate_filer_url,
    validate_folder,
)


def test_resolve_within_blocks_traversal(tmp_path):
    base = str(tmp_path / "base")
    with pytest.raises(ValidationError):
        resolve_within(base, "/etc/passwd")
    with pytest.raises(ValidationError):
        resolve_within(base, str(tmp_path / "base" / ".." / "sibling"))


def test_resolve_within_allows_subpath(tmp_path):
    base = str(tmp_path / "base")
    got = resolve_within(base, str(tmp_path / "base" / "sub" / "x.jpg"))
    assert got.startswith(str(tmp_path / "base"))


def test_resolve_within_empty_base_unrestricted():
    assert resolve_within("", "/etc") == "/etc"


def test_validate_folder():
    cfg = AppConfig()
    assert validate_folder(cfg, "accept") == "accept"
    with pytest.raises(ValidationError):
        validate_folder(cfg, "evil")


def test_validate_filer_url():
    cfg = AppConfig()
    with pytest.raises(ValidationError):
        validate_filer_url(cfg, "")
    with pytest.raises(ValidationError):
        validate_filer_url(cfg, "ftp://host")
    with pytest.raises(ValidationError):
        validate_filer_url(cfg, "notaurl")
    assert validate_filer_url(cfg, "http://localhost:8888") == "http://localhost:8888"


def test_validate_filer_url_host_allowlist():
    cfg = AppConfig(allowed_filer_hosts=["good.host"])
    assert validate_filer_url(cfg, "http://good.host:8888")
    with pytest.raises(ValidationError):
        validate_filer_url(cfg, "http://evil.host:8888")


def test_validate_filename_ok():
    assert validate_filename("ABC_1_a.jpg") == "ABC_1_a.jpg"
    assert validate_filename("한글.jpg") == "한글.jpg"
    assert validate_filename("..dotfile.jpg") == "..dotfile.jpg"  # 정확히 '..'만 거부


@pytest.mark.parametrize("bad", ["", ".", "..", "../x", "a/b", "a\\b", "x\x00y"])
def test_validate_filename_rejects_traversal(bad):
    with pytest.raises(ValidationError):
        validate_filename(bad)


def test_validate_category_regex_ok():
    assert validate_category_regex(r"^([A-Z]+_\d+)") == r"^([A-Z]+_\d+)"


@pytest.mark.parametrize("bad", ["[", "(", "*abc", "(?P<x>"])
def test_validate_category_regex_rejects_invalid(bad):
    with pytest.raises(ValidationError):
        validate_category_regex(bad)
