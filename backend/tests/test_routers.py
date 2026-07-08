"""라우터 통합 테스트 (TestClient + respx)."""

import io
import zipfile

import respx
from httpx import Response

FILER = "http://filer.test:8888"


def _listing(names):
    return Response(200, json={
        "Entries": [{"FullPath": f"/accept/{n}", "FileSize": 1} for n in names],
        "ShouldDisplayLoadMore": False,
    })


# ── 인증 (A1) ─────────────────────────────────────────────────────────────────

def test_auth_missing_token_401(client):
    assert client.get("/api/settings").status_code == 401


def test_auth_header_token_ok_and_no_leak(client, auth):
    r = client.get("/api/settings", headers=auth)
    assert r.status_code == 200
    assert "api_token" not in r.json()


def test_auth_query_token_ok(client, token):
    # SSE/preview 경로용 쿼리 토큰
    r = client.post(f"/api/upload/{'x' * 32}/cancel?token={token}")
    assert r.status_code == 200


def test_auth_wrong_token_401(client):
    assert client.get("/api/settings", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_auth_query_wrong_token_401(client):
    # 쿼리 토큰 경로도 잘못된 토큰을 거부해야 함
    assert client.post(f"/api/upload/{'x' * 32}/cancel?token=wrong").status_code == 401


# ── 설정 ─────────────────────────────────────────────────────────────────────

def test_settings_put_ge_constraint(client, auth):
    assert client.put("/api/settings", headers=auth, json={"retry_count": 0}).status_code == 422


def test_settings_put_bad_filer_url(client, auth):
    assert client.put("/api/settings", headers=auth, json={"filer_url": "ftp://x"}).status_code == 400


def test_settings_put_valid_filer_url(client, auth):
    r = client.put("/api/settings", headers=auth, json={"filer_url": "http://localhost:8888"})
    assert r.status_code == 200 and r.json()["filer_url"] == "http://localhost:8888"


def test_settings_folders(client, auth):
    assert client.get("/api/settings/folders", headers=auth).json() == ["accept", "non_accept"]


def test_settings_put_bad_category_regex(client, auth):
    assert client.put("/api/settings", headers=auth, json={"category_regex": "["}).status_code == 400


def test_settings_put_valid_category_regex(client, auth):
    r = client.put("/api/settings", headers=auth, json={"category_regex": r"^(\w+)"})
    assert r.status_code == 200 and r.json()["category_regex"] == r"^(\w+)"


@respx.mock
def test_settings_test_connection(client, auth, configured):
    respx.get(FILER).mock(return_value=Response(200, text="SeaweedFS Filer 3.60</span>"))
    r = client.get("/api/settings/test", headers=auth)
    assert r.status_code == 200 and r.json()["ok"] is True and r.json()["version"] == "3.60"


# ── 브라우즈 ─────────────────────────────────────────────────────────────────

@respx.mock
def test_browse_list(client, auth, configured):
    respx.get(f"{FILER}/accept/").mock(return_value=_listing(["ABC_1_a.jpg", "ABC_1_b.jpg"]))
    r = client.get("/api/browse/accept", headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 2 and len(body["files"]) == 2


@respx.mock
def test_browse_stats(client, auth, configured):
    respx.get(f"{FILER}/accept/").mock(return_value=_listing(["ABC_1_a.jpg", "XYZ_2_c.jpg"]))
    r = client.get("/api/browse/accept/stats", headers=auth)
    assert r.status_code == 200 and r.json()["total"] == 2


def test_browse_bad_folder_400(client, auth):
    assert client.get("/api/browse/evil", headers=auth).status_code == 400


@respx.mock
def test_browse_list_upstream_error_not_500(client, auth, configured):
    # filer가 404를 주면 500으로 새지 않고 상류 상태를 반영해야 함
    respx.get(f"{FILER}/accept/").mock(return_value=Response(404))
    r = client.get("/api/browse/accept", headers=auth)
    assert r.status_code == 404


@respx.mock
def test_browse_stats_upstream_error_not_500(client, auth, configured):
    respx.get(f"{FILER}/accept/").mock(return_value=Response(503))
    r = client.get("/api/browse/accept/stats", headers=auth)
    assert r.status_code == 503


@respx.mock
def test_browse_preview_content_type(client, auth, configured):
    respx.get(f"{FILER}/accept/x.png").mock(
        return_value=Response(200, content=b"PNG", headers={"Content-Type": "image/png"})
    )
    r = client.get("/api/browse/accept/preview/x.png", headers=auth)
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"


@respx.mock
def test_browse_preview_404_propagates(client, auth, configured):
    respx.get(f"{FILER}/accept/missing.jpg").mock(return_value=Response(404))
    r = client.get("/api/browse/accept/preview/missing.jpg", headers=auth)
    assert r.status_code == 404  # 500이 아님


# ── 업로드 ───────────────────────────────────────────────────────────────────

def test_upload_bad_folder_400(client, auth, configured):
    _, base = configured
    r = client.post("/api/upload/start", headers=auth,
                    json={"local_dir": base, "remote_dir": "evil", "pattern": "*.jpg"})
    assert r.status_code == 400


def test_upload_path_traversal_400(client, auth, configured):
    r = client.post("/api/upload/start", headers=auth,
                    json={"local_dir": "/etc", "remote_dir": "accept", "pattern": "*.jpg"})
    assert r.status_code == 400


def test_upload_start_valid(client, auth, configured):
    _, base = configured
    r = client.post("/api/upload/start", headers=auth,
                    json={"local_dir": base, "remote_dir": "accept", "pattern": "*.jpg"})
    assert r.status_code == 200 and "task_id" in r.json()


def test_upload_cancel(client, auth):
    assert client.post(f"/api/upload/{'x' * 32}/cancel", headers=auth).json() == {"cancelled": False}


# ── 다운로드 ─────────────────────────────────────────────────────────────────

def test_download_path_traversal_400(client, auth, configured):
    r = client.post("/api/download/start", headers=auth,
                    json={"remote_dir": "accept", "local_dir": "/etc"})
    assert r.status_code == 400


@respx.mock
def test_download_file_to_browser(client, auth, configured):
    respx.get(f"{FILER}/accept/x.png").mock(
        return_value=Response(200, content=b"PNG", headers={"Content-Type": "image/png"})
    )
    r = client.get("/api/download/file/accept/x.png", headers=auth)
    assert r.status_code == 200
    assert r.content == b"PNG"
    assert 'attachment; filename="x.png"' in r.headers["content-disposition"]


def test_download_file_bad_folder_400(client, auth, configured):
    assert client.get("/api/download/file/evil/x.png", headers=auth).status_code == 400


def test_download_file_traversal_filename_400(client, auth, configured):
    # '..'(인코딩)은 filer 상위 네임스페이스 접근 시도이므로 400.
    # 원시 '..'는 클라이언트가 정규화하므로 %2e%2e로 핸들러까지 전달한다.
    assert client.get("/api/download/file/accept/%2e%2e", headers=auth).status_code == 400


@respx.mock
def test_download_file_non_ascii_filename(client, auth, configured):
    # 한글 파일명이 latin-1 헤더 인코딩에서 500나지 않고 RFC 5987로 인코딩돼야 함
    respx.get(f"{FILER}/accept/한글.png").mock(
        return_value=Response(200, content=b"PNG", headers={"Content-Type": "image/png"})
    )
    r = client.get("/api/download/file/accept/한글.png", headers=auth)
    assert r.status_code == 200
    assert r.content == b"PNG"
    cd = r.headers["content-disposition"]
    assert "filename*=UTF-8''" in cd
    assert "%ED%95%9C%EA%B8%80" in cd  # '한글' UTF-8 percent-encoding


@respx.mock
def test_download_file_upstream_404_not_500(client, auth, configured):
    respx.get(f"{FILER}/accept/missing.png").mock(return_value=Response(404))
    r = client.get("/api/download/file/accept/missing.png", headers=auth)
    assert r.status_code == 404  # 500이 아님


def test_download_file_requires_token(client, configured):
    assert client.get("/api/download/file/accept/x.png").status_code == 401


@respx.mock
def test_download_zip_streams_valid_archive(client, auth, configured):
    respx.get(f"{FILER}/accept/").mock(return_value=_listing(["ABC_1_a.jpg", "ABC_1_b.jpg"]))
    respx.get(f"{FILER}/accept/ABC_1_a.jpg").mock(return_value=Response(200, content=b"AAA"))
    respx.get(f"{FILER}/accept/ABC_1_b.jpg").mock(return_value=Response(200, content=b"BBB"))
    r = client.get("/api/download/zip?remote_dir=accept&category=ABC_1", headers=auth)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/zip")
    assert 'filename="accept_ABC_1.zip"' in r.headers["content-disposition"]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert set(z.namelist()) == {"ABC_1_a.jpg", "ABC_1_b.jpg"}
    assert z.read("ABC_1_a.jpg") == b"AAA"


@respx.mock
def test_download_zip_empty_404(client, auth, configured):
    respx.get(f"{FILER}/accept/").mock(return_value=_listing(["ABC_1_a.jpg"]))
    r = client.get("/api/download/zip?remote_dir=accept&category=NOPE", headers=auth)
    assert r.status_code == 404


def test_download_zip_requires_token(client, configured):
    assert client.get("/api/download/zip?remote_dir=accept").status_code == 401


@respx.mock
def test_download_start_upstream_error_not_500(client, auth, configured):
    _, base = configured
    # 파일 인덱스 조회 중 filer가 오류를 주면 500으로 새지 않아야 함
    respx.get(f"{FILER}/accept/").mock(return_value=Response(502))
    r = client.post("/api/download/start", headers=auth,
                    json={"remote_dir": "accept", "local_dir": base})
    assert r.status_code == 502


@respx.mock
def test_download_start_with_category(client, auth, configured):
    _, base = configured
    respx.get(f"{FILER}/accept/").mock(return_value=_listing(["ABC_1_a.jpg", "ABC_1_b.jpg", "XYZ_2_c.jpg"]))
    r = client.post("/api/download/start", headers=auth,
                    json={"remote_dir": "accept", "local_dir": base, "category": "ABC_1"})
    assert r.status_code == 200 and r.json()["file_count"] == 2


@respx.mock
def test_download_file_range_206(client, auth, configured):
    # Range 요청은 filer로 전달되고 206 + Content-Range가 그대로 반환돼야 함
    respx.get(f"{FILER}/accept/big.bin").mock(return_value=Response(
        206, content=b"AA",
        headers={"Content-Range": "bytes 0-1/10", "Accept-Ranges": "bytes",
                 "Content-Type": "application/octet-stream"},
    ))
    r = client.get("/api/download/file/accept/big.bin",
                   headers={**auth, "Range": "bytes=0-1"})
    assert r.status_code == 206
    assert r.headers["content-range"] == "bytes 0-1/10"
    assert r.content == b"AA"


# ── 스코프 / API 키 (F2) ──────────────────────────────────────────────────────

def test_scope_reader_denied_write_and_admin(client, auth, cfg):
    from backend.config import add_api_key
    _, raw = add_api_key("reader", ["read"])
    rh = {"Authorization": f"Bearer {raw}"}
    assert client.get("/api/settings", headers=rh).status_code == 200          # read OK
    assert client.put("/api/settings", headers=rh, json={"timeout": 10}).status_code == 403  # admin
    r = client.post("/api/upload/start", headers=rh,
                    json={"local_dir": "/x", "remote_dir": "accept", "pattern": "*.jpg"})
    assert r.status_code == 403                                                # write


def test_scope_writer_can_upload(client, configured):
    from backend.config import add_api_key
    _, base = configured
    _, raw = add_api_key("writer", ["read", "write"])
    rh = {"Authorization": f"Bearer {raw}"}
    r = client.post("/api/upload/start", headers=rh,
                    json={"local_dir": base, "remote_dir": "accept", "pattern": "*.jpg"})
    assert r.status_code == 200 and "task_id" in r.json()


def test_api_key_management_flow(client, auth):
    r = client.post("/api/settings/keys", headers=auth, json={"label": "svc", "scopes": ["read"]})
    assert r.status_code == 200
    body = r.json()
    assert body["token"] and body["scopes"] == ["read"]
    kid = body["id"]

    listed = client.get("/api/settings/keys", headers=auth).json()
    assert any(k["id"] == kid for k in listed)
    assert all("token" not in k and "token_sha256" not in k for k in listed)

    # 발급된 키로 read 접근 가능
    rh = {"Authorization": f"Bearer {body['token']}"}
    assert client.get("/api/settings/folders", headers=rh).status_code == 200

    assert client.delete(f"/api/settings/keys/{kid}", headers=auth).status_code == 200
    assert client.delete(f"/api/settings/keys/{kid}", headers=auth).status_code == 404
    # 폐기 후에는 인증 실패
    assert client.get("/api/settings/folders", headers=rh).status_code == 401


def test_settings_response_excludes_api_keys(client, auth):
    client.post("/api/settings/keys", headers=auth, json={"label": "svc", "scopes": ["read"]})
    body = client.get("/api/settings", headers=auth).json()
    assert "api_keys" not in body and "api_token" not in body


# ── 태그 메타 (F3) ────────────────────────────────────────────────────────────

@respx.mock
def test_tag_set_and_filter(client, auth, configured):
    respx.get(f"{FILER}/accept/").mock(return_value=_listing(["ABC_1_a.jpg", "ABC_1_b.jpg"]))
    assert client.get("/api/browse/accept", headers=auth).status_code == 200  # 인덱스/메타 채움

    r = client.put("/api/browse/accept/ABC_1_a.jpg/tags", headers=auth, json={"tags": ["fav", "x"]})
    assert r.status_code == 200 and r.json()["tags"] == ["fav", "x"]

    r = client.get("/api/browse/accept?tag=fav", headers=auth)
    body = r.json()
    assert body["total"] == 1
    assert body["files"][0]["name"] == "ABC_1_a.jpg"
    assert body["files"][0]["tags"] == ["fav", "x"]


def test_tag_update_requires_write(client, configured):
    from backend.config import add_api_key
    _, raw = add_api_key("reader", ["read"])
    rh = {"Authorization": f"Bearer {raw}"}
    r = client.put("/api/browse/accept/x.jpg/tags", headers=rh, json={"tags": ["a"]})
    assert r.status_code == 403


def test_tag_update_rejects_too_many_tags(client, auth, configured):
    r = client.put("/api/browse/accept/x.jpg/tags", headers=auth,
                   json={"tags": [f"t{i}" for i in range(51)]})
    assert r.status_code == 422
