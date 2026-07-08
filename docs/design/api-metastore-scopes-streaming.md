# 설계: 메타 스토어 · API 키/스코프 · 단일 파일 스트리밍(Range)

대상 브랜치: `security-hardening-and-tests` · 상태: 설계 → 구현

직전 리뷰에서 도출한 "데이터레이크로서 부족한 점" 중 사용자가 선택한 3개 기능을
설계한다. 세 기능은 서로 독립적으로 동작하되, 인증(스코프)은 신규 엔드포인트에도
일관 적용된다.

- **F1. 단일 파일 스트리밍 + HTTP Range** — 큰 파일 메모리 적재 제거, 이어받기 지원
- **F2. API 키 + 스코프** — 단일 공유 토큰의 한계 해소(클라이언트별 키·권한·폐기)
- **F3. SQLite 메타 스토어 + 태그 검색** — 파일명 정규식 분류를 영속 메타로 보강

호환성 원칙: 기존 API/테스트 계약을 깨지 않는다. 인증은 마스터 `api_token`이 모든
스코프를 갖도록 하여 기존 클라이언트가 그대로 동작한다. 인증 미설정(로컬 단독)
경로도 유지한다.

---

## F1. 단일 파일 스트리밍 + Range

### 문제
`seaweed_client.proxy_image()`가 `resp.content`로 **파일 전체를 메모리에 적재**한 뒤
반환한다. `download_file`·`preview_image` 두 라우터가 이를 사용 → 대용량/동시 요청에
취약하고, 부분 요청(이어받기)이 불가능하다.

### 설계
`seaweed_client`에 스트리밍 오픈 헬퍼를 추가한다.

```python
async def open_upstream(cfg, folder, filename, range_header: str | None):
    """filer에 GET(stream)을 열고 응답 객체를 반환. 호출측이 aclose 책임."""
    client = get_async_client()
    headers = {"Range": range_header} if range_header else {}
    req = client.build_request("GET", f"{cfg.filer_url}/{folder}/{filename}",
                               headers=headers)
    resp = await client.send(req, stream=True)
    return resp
```

라우터(`download_file`, `preview_image`)는:
1. `request.headers.get("range")`를 filer로 전달
2. 상류 status ≥ 400 이면 `aclose()` 후 `to_http_error`
3. 통과 헤더(Content-Type, Content-Length, Accept-Ranges, Content-Range)를 구성해
   `StreamingResponse(_body(resp), status_code=resp.status_code, headers=...)` 반환
4. `_body`는 `resp.aiter_bytes()`를 yield하고 `finally`에서 `resp.aclose()`

```python
async def _stream_body(resp):
    try:
        async for chunk in resp.aiter_bytes():
            yield chunk
    finally:
        await resp.aclose()
```

- 다운로드는 기존대로 `Content-Disposition`(RFC 5987) 유지.
- 미리보기는 attachment 없이 스트리밍.
- filer가 206을 주면 그대로 206 + `Content-Range` 전달(이어받기).
- `proxy_image`는 스트리밍 헬퍼를 감싼 하위호환 래퍼로 유지하거나 호출부를 교체.

### 영향/리스크
- respx 목은 스트리밍 응답도 `aiter_bytes`로 처리 가능 → 기존 테스트 유지.
- 파일명 검증(`checked_filename`)·폴더 검증은 그대로 선행.

---

## F2. API 키 + 스코프

### 스코프 정의
| 스코프 | 허용 |
|---|---|
| `read` | browse/*, download file·zip·preview, settings GET·folders·test, task progress |
| `write` | upload start·cancel, 서버저장 download start·cancel, 파일 태그 수정 |
| `admin` | settings PUT, API 키 관리(생성/조회/폐기) |

- 마스터 `api_token` = `{read, write, admin}` (하위호환: 기존 단일 토큰 사용자 무영향).
- API 키는 부분 스코프 부여 가능.

### 저장 모델 (`models.py`)
```python
class ApiKey(BaseModel):
    id: str                 # uuid4 hex
    label: str
    scopes: List[Literal["read","write","admin"]]
    token_sha256: str       # 원문은 저장하지 않음(생성 시 1회만 반환)
    created_at: str
```
`AppConfig.api_keys: List[ApiKey] = []` 추가. 키 원문은 sha256 해시로만 저장(마스터
토큰은 기존과 동일하게 평문 유지 — 하위호환).

### 인증 (`auth.py`)
```python
def _resolve_scopes(cfg, provided) -> set[str] | None:
    if cfg.api_token and compare_digest(provided, cfg.api_token):
        return {"read","write","admin"}
    h = sha256(provided).hexdigest()
    for k in cfg.api_keys:
        if compare_digest(h, k.token_sha256):
            return set(k.scopes)
    return None

def require_scope(scope: str) -> Callable:
    def dep(request, token=Query(None)):
        cfg = load_config()
        if not cfg.api_token and not cfg.api_keys:
            return                      # 인증 비활성(로컬)
        provided = _extract(request, token)     # Bearer 헤더 또는 ?token=
        scopes = _resolve_scopes(cfg, provided) if provided else None
        if scopes is None:
            raise HTTPException(401, "인증이 필요합니다.")
        if scope not in scopes:
            raise HTTPException(403, "권한(스코프)이 부족합니다.")
    return dep
```
- 기존 `require_token`은 `require_scope("read")` 동등물로 대체.
- 상수시간 비교 유지(`secrets.compare_digest`).

### 라우터 배선
| 라우터 | 배선 |
|---|---|
| browse | router-level `read` |
| download | GET file/zip/preview/progress = `read`, start/cancel = `write` |
| upload | start/cancel = `write`, progress = `read` |
| settings | GET·folders·test = `read`, PUT = `admin`, keys/* = `admin` |

### 키 관리 엔드포인트 (`settings.py`, admin)
| 메서드·경로 | 설명 |
|---|---|
| `POST /api/settings/keys` | `{label, scopes}` → 키 **생성(원문 1회 반환)** |
| `GET /api/settings/keys` | 키 메타 목록(원문/해시 제외) |
| `DELETE /api/settings/keys/{id}` | 키 폐기 |

### 하위호환
기존 테스트는 마스터 토큰(모든 스코프)으로 접근 → 그대로 통과. 무토큰 401 유지.

---

## F3. SQLite 메타 스토어 + 태그 검색

### 문제
카테고리는 파일명 정규식에서 파생될 뿐이고, 인덱스는 매 조회 시 filer 전체 listing을
메모리에 적재(TTL 60초). 태그·업로더·기간 같은 영속 메타·검색이 없다.

### 저장소 (`services/meta_store.py`, 신규)
표준 라이브러리 `sqlite3`. 경로: `SWM_DB_PATH` env > `AppConfig.db_path` > 기본
`<config 디렉터리>/swm_meta.db`. 동기 API를 `asyncio.to_thread`로 감싸 async 핸들러에서 호출.

스키마:
```sql
CREATE TABLE IF NOT EXISTS files (
  folder TEXT NOT NULL,
  name   TEXT NOT NULL,
  size   INTEGER NOT NULL DEFAULT 0,
  category TEXT,
  first_seen_at TEXT,
  uploaded_by   TEXT,
  PRIMARY KEY (folder, name)
);
CREATE TABLE IF NOT EXISTS file_tags (
  folder TEXT NOT NULL,
  name   TEXT NOT NULL,
  tag    TEXT NOT NULL,
  PRIMARY KEY (folder, name, tag)
);
CREATE INDEX IF NOT EXISTS ix_file_tags_tag ON file_tags(tag);
```

함수:
- `init_db(path)` — 스키마 생성(startup lifespan에서 호출)
- `upsert_files(folder, entries)` — listing 동기화. size/category 갱신, `first_seen_at`은
  최초 1회만 설정. **태그/uploaded_by는 보존**(listing이 덮어쓰지 않음).
- `set_tags(folder, name, tags)` — 파일 태그 치환
- `get_tags_map(folder, names)` — 응답 표시용 name→tags
- `names_with_tag(folder, tag)` — 태그 필터용 name 집합
- `mark_uploaded(folder, names, uploaded_by)` — 업로드 완료 시 업로더 기록(best-effort)

### 통합
- `get_file_index()`가 filer listing 후 `upsert_files`를 **백그라운드 best-effort** 호출
  (메타 실패가 브라우징을 막지 않도록 예외 격리).
- `list_files(..., tag=None)`:
  - `tag` 주어지면 `names_with_tag`로 name 집합을 구해 in-memory 엔트리를 교집합.
  - 반환 엔트리에 `tags`를 채워줌(`get_tags_map`).
- `FileEntry`에 `tags: List[str] = []` 추가(응답 스키마 확장, 기존 소비자 무영향).

### 신규/변경 엔드포인트 (`browse.py`)
| 메서드·경로 | 스코프 | 설명 |
|---|---|---|
| `GET /api/browse/{folder}?tag=&category=&search=&page=` | read | 태그 필터 추가 |
| `PUT /api/browse/{folder}/{filename}/tags` | write | `{tags:[...]}` 태그 치환 |

업로더: `upload start`가 인증 주체 라벨을 `task_manager.start_upload(..., uploaded_by)`로
전달 → 완료 콜백에서 `mark_uploaded`.

### 테스트 격리
`conftest.iso` 픽스처가 `meta_store`의 DB 경로를 `tmp_path`로 지정하고 커넥션/스키마를
초기화하도록 확장.

---

## 구현 순서(의존성)
1. `models.py` — ApiKey, `api_keys`, `db_path`, `FileEntry.tags`, 태그 요청 스키마
2. `services/meta_store.py` — 신규
3. `auth.py` — `require_scope`, 스코프 해석
4. `services/seaweed_client.py` — `open_upstream`(스트리밍), 메타 upsert/태그 통합
5. `routers/*` — 스코프 배선, 스트리밍 다운로드/미리보기, 태그 엔드포인트, 키 관리
6. `main.py` — startup DB init
7. `tests/` + `conftest.py` — DB 격리 + 신규 테스트

## 검증 기준(완료 정의)
- 백엔드 pytest 전부 통과(기존 + 신규), 프론트 vitest/빌드 통과
- Range 요청 시 206 + Content-Range, 무Range 시 200 전체
- read 키로 write/admin 접근 → 403, 무토큰 → 401, 마스터 토큰 → 전부 허용
- 태그 설정 후 재조회/재기동에도 태그 유지(영속), 태그 필터 동작
- 독립 리뷰 레인(code-reviewer)에서 승인

## 범위 밖(문서화만)
- presigned URL, S3 게이트웨이 병행(별도 논의)
- 다중 uvicorn 워커 공유 상태(캐시/태스크는 여전히 프로세스 메모리)
- 파일 삭제/이름변경 API
