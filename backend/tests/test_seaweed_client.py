"""seaweed_client: 카테고리 / 캐시 / 페이지네이션 / 프록시 / 전송 / ZIP 스트림."""

import io
import zipfile

import httpx
import pytest
import respx
from httpx import Response

from backend.models import AppConfig
from backend.services import seaweed_client as sc

FILER = "http://filer.test:8888"


async def _collect_zip(agen) -> zipfile.ZipFile:
    data = b"".join([chunk async for chunk in agen])
    return zipfile.ZipFile(io.BytesIO(data))


def _cfg(**kw):
    return AppConfig(filer_url=FILER, retry_count=kw.pop("retry_count", 2), timeout=5, **kw)


# ── extract_category ──────────────────────────────────────────────────────────

def test_extract_category_match_and_unknown():
    assert sc.extract_category("ABC_12_photo.jpg") == "ABC_12"
    assert sc.extract_category("lowercase_1.jpg") == "unknown"
    assert sc.extract_category("random.jpg") == "unknown"


def test_extract_category_custom_regex():
    assert sc.extract_category("cat-007-x.jpg", r"^([a-z]+-\d+)") == "cat-007"


# ── 페이지네이션 + 캐시 ───────────────────────────────────────────────────────

@respx.mock
async def test_pagination_and_caching(iso):
    route = respx.get(f"{FILER}/accept/").mock(side_effect=[
        Response(200, json={
            "Entries": [{"FullPath": "/accept/ABC_1_a.jpg", "FileSize": 10}],
            "ShouldDisplayLoadMore": True, "LastFileName": "ABC_1_a.jpg",
        }),
        Response(200, json={
            "Entries": [{"FullPath": "/accept/ABC_2_b.jpg", "FileSize": 20}],
            "ShouldDisplayLoadMore": False,
        }),
    ])
    cfg = _cfg()
    idx = await sc.get_file_index(cfg, "accept")
    assert len(idx.entries) == 2
    assert route.call_count == 2  # 두 페이지 fetch

    # 두 번째 호출은 캐시 → 추가 fetch 없음
    idx2 = await sc.get_file_index(cfg, "accept")
    assert idx2 is idx
    assert route.call_count == 2


@respx.mock
async def test_cache_invalidation_forces_refetch(iso):
    route = respx.get(f"{FILER}/accept/").mock(return_value=Response(200, json={
        "Entries": [{"FullPath": "/accept/ABC_1_a.jpg", "FileSize": 10}],
        "ShouldDisplayLoadMore": False,
    }))
    cfg = _cfg()
    await sc.get_file_index(cfg, "accept")
    assert route.call_count == 1
    sc.invalidate_cache("accept")  # 업로드 후처럼 캐시 무효화
    await sc.get_file_index(cfg, "accept")
    assert route.call_count == 2  # 재조회 발생


@respx.mock
async def test_list_files_filter_and_search(iso):
    respx.get(f"{FILER}/accept/").mock(return_value=Response(200, json={
        "Entries": [
            {"FullPath": "/accept/ABC_1_a.jpg", "FileSize": 10},
            {"FullPath": "/accept/ABC_1_b.jpg", "FileSize": 20},
            {"FullPath": "/accept/XYZ_9_c.jpg", "FileSize": 30},
        ],
        "ShouldDisplayLoadMore": False,
    }))
    cfg = _cfg()
    # 카테고리 필터
    files, total = await sc.list_files(cfg, "accept", category="ABC_1")
    assert total == 2 and all(f.category == "ABC_1" for f in files)
    # 검색
    files, total = await sc.list_files(cfg, "accept", search="xyz")
    assert total == 1 and files[0].name == "XYZ_9_c.jpg"
    # 페이지네이션
    files, total = await sc.list_files(cfg, "accept", page=1, page_size=2)
    assert total == 3 and len(files) == 2


@respx.mock
async def test_filenames_for_category(iso):
    respx.get(f"{FILER}/accept/").mock(return_value=Response(200, json={
        "Entries": [
            {"FullPath": "/accept/ABC_1_a.jpg", "FileSize": 10},
            {"FullPath": "/accept/XYZ_9_c.jpg", "FileSize": 30},
        ],
        "ShouldDisplayLoadMore": False,
    }))
    cfg = _cfg()
    assert await sc.filenames_for_category(cfg, "accept", "ABC_1") == ["ABC_1_a.jpg"]
    assert len(await sc.filenames_for_category(cfg, "accept", None)) == 2


@respx.mock
async def test_get_stats(iso):
    respx.get(f"{FILER}/accept/").mock(return_value=Response(200, json={
        "Entries": [
            {"FullPath": "/accept/ABC_1_a.jpg", "FileSize": 10},
            {"FullPath": "/accept/ABC_1_b.jpg", "FileSize": 20},
        ],
        "ShouldDisplayLoadMore": False,
    }))
    total, stats = await sc.get_stats(_cfg(), "accept")
    assert total == 2
    assert stats[0].category == "ABC_1" and stats[0].count == 2


# ── 프록시 / 연결 테스트 ──────────────────────────────────────────────────────

@respx.mock
async def test_proxy_image_returns_content_type(iso):
    respx.get(f"{FILER}/accept/x.png").mock(
        return_value=Response(200, content=b"PNGDATA", headers={"Content-Type": "image/png"})
    )
    content, ctype = await sc.proxy_image(_cfg(), "accept", "x.png")
    assert content == b"PNGDATA" and ctype == "image/png"


@respx.mock
async def test_proxy_image_raises_on_404(iso):
    respx.get(f"{FILER}/accept/missing.jpg").mock(return_value=Response(404))
    with pytest.raises(httpx.HTTPStatusError):
        await sc.proxy_image(_cfg(), "accept", "missing.jpg")


@respx.mock
async def test_test_connection_parses_version(iso):
    respx.get(FILER).mock(return_value=Response(200, text="<h1>SeaweedFS Filer 3.59</h1>"))
    ok, ver = await sc.test_connection(_cfg())
    assert ok and ver == "3.59"


async def test_test_connection_empty_url(iso):
    ok, msg = await sc.test_connection(AppConfig(filer_url=""))
    assert ok is False and "filer_url" in msg


# ── 단일 파일 전송 (동기) ─────────────────────────────────────────────────────

@respx.mock
def test_upload_single_file_success(iso, tmp_path):
    f = tmp_path / "a.jpg"
    f.write_bytes(b"img")
    respx.post(f"{FILER}/accept/a.jpg").mock(return_value=Response(201))
    ok, err = sc.upload_single_file(_cfg(), str(f), "accept")
    assert ok is True and err == ""


@respx.mock
def test_upload_single_file_retry_then_fail(iso, tmp_path, monkeypatch):
    monkeypatch.setattr(sc.time, "sleep", lambda *_: None)  # 재시도 간 대기 제거
    f = tmp_path / "a.jpg"
    f.write_bytes(b"img")
    route = respx.post(f"{FILER}/accept/a.jpg").mock(return_value=Response(500))
    ok, err = sc.upload_single_file(_cfg(retry_count=2), str(f), "accept")
    assert ok is False and "HTTP 500" in err
    assert route.call_count == 2  # 재시도 횟수만큼 호출


def test_upload_single_file_retry_count_zero_no_crash(iso, tmp_path):
    f = tmp_path / "a.jpg"
    f.write_bytes(b"img")
    # ge=1 검증을 우회해 retry_count=0을 강제(방어적 err 초기화 경로 확인).
    # 루프가 한 번도 돌지 않아도 UnboundLocalError 없이 실패를 반환해야 함.
    bad_cfg = AppConfig.model_construct(filer_url=FILER, retry_count=0, timeout=5)
    ok, err = sc.upload_single_file(bad_cfg, str(f), "accept")
    assert ok is False and isinstance(err, str) and err


@respx.mock
def test_download_single_file_success_writes(iso, tmp_path):
    respx.get(f"{FILER}/accept/a.jpg").mock(return_value=Response(200, content=b"DATA"))
    ok, err, skipped = sc.download_single_file(_cfg(), "accept", "a.jpg", str(tmp_path), False)
    assert ok is True and skipped is False
    assert (tmp_path / "a.jpg").read_bytes() == b"DATA"


def test_download_single_file_skip_existing(iso, tmp_path):
    (tmp_path / "a.jpg").write_bytes(b"old")
    ok, err, skipped = sc.download_single_file(_cfg(), "accept", "a.jpg", str(tmp_path), True)
    assert ok is True and skipped is True  # 네트워크 호출 없이 스킵


# ── 브라우저 직접 다운로드 (스트리밍 ZIP) ──────────────────────────────────────

@respx.mock
async def test_stream_zip_produces_valid_archive(iso):
    respx.get(f"{FILER}/accept/a.jpg").mock(return_value=Response(200, content=b"AAA"))
    respx.get(f"{FILER}/accept/b.jpg").mock(return_value=Response(200, content=b"BBBB"))
    zf = await _collect_zip(sc.stream_zip(_cfg(), "accept", ["a.jpg", "b.jpg"]))
    assert set(zf.namelist()) == {"a.jpg", "b.jpg"}
    assert zf.read("a.jpg") == b"AAA"
    assert zf.read("b.jpg") == b"BBBB"
    assert zf.testzip() is None  # 아카이브 무결성 OK


@respx.mock
async def test_stream_zip_skips_failed_files(iso):
    respx.get(f"{FILER}/accept/ok.jpg").mock(return_value=Response(200, content=b"OK"))
    respx.get(f"{FILER}/accept/missing.jpg").mock(return_value=Response(404))
    respx.get(f"{FILER}/accept/boom.jpg").mock(side_effect=httpx.ConnectError("down"))
    zf = await _collect_zip(sc.stream_zip(_cfg(), "accept", ["ok.jpg", "missing.jpg", "boom.jpg"]))
    assert zf.namelist() == ["ok.jpg"]  # 실패/404 파일은 제외


async def test_stream_zip_empty_filenames_valid_empty_archive(iso):
    zf = await _collect_zip(sc.stream_zip(_cfg(), "accept", []))
    assert zf.namelist() == []  # 유효한 빈 zip
