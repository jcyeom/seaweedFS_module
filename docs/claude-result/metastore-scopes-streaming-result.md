# 구현 결과: 메타 스토어 · API 키/스코프 · 단일 파일 스트리밍(Range)

설계 문서: [`docs/design/api-metastore-scopes-streaming.md`](../design/api-metastore-scopes-streaming.md)

직전 논의에서 사용자가 선택한 3개 기능을 설계 → 구현 → 검증 → 테스트까지 완료했다.
기존 API/테스트 계약과 하위호환을 유지한다.

## 진행 상황

- [x] 설계 문서 작성 (`docs/design/`)
- [x] F1 단일 파일 스트리밍 + HTTP Range
- [x] F2 API 키 + 스코프(read/write/admin)
- [x] F3 SQLite 메타 스토어 + 태그 검색
- [x] 신규 테스트 작성 (백엔드 +25)
- [x] 독립 코드리뷰(code-reviewer) → 지적 반영
- [x] 백엔드/프론트엔드 스위트 + 빌드 통과
- [ ] 커밋 (요청 시)

## 검증 요약

| 항목 | 결과 |
|---|---|
| 백엔드 pytest | **107 passed** (기존 82 → 신규 포함) |
| 프론트엔드 vitest | **29 passed** |
| 프론트엔드 빌드 | **성공** |
| 독립 리뷰 | HIGH 1 + MEDIUM 2 지적 → **전부 반영** 후 재검증 |

재현:
```bash
SWM_CONFIG_PATH=/tmp/swm-test.json .venv/bin/python -m pytest backend/tests -q
cd frontend && npx vitest run && npm run build
```

---

## F1. 단일 파일 스트리밍 + HTTP Range

- `seaweed_client.open_upstream()` / `stream_upstream_body()` 추가: filer에 스트리밍 GET을
  열고 본문을 청크로 흘려보내며, 종료/에러/조기반환 모든 경로에서 `aclose()`로 커넥션을 닫음.
- `download_file`·`preview_image`가 전체 메모리 적재(`resp.content`) 대신 스트리밍.
- 클라이언트 `Range` 헤더를 filer로 전달 → 206 + `Content-Range`/`Accept-Ranges` 통과(이어받기).
- 리뷰 지적 반영(HIGH): `Accept-Encoding: identity`를 강제해 상류 압축으로 인한
  Content-Length 불일치(잘림/행) 방지.
- `_common.passthrough_headers()`로 이어받기/캐시 헤더만 선별 전달.

## F2. API 키 + 스코프

- 스코프 `read`/`write`/`admin`. 마스터 `api_token` = 전체 스코프(하위호환).
- `auth.require_scope(scope)` 의존성 팩토리 + `resolve_scopes()`(상수시간 비교, 키는 sha256 해시 비교).
- 라우터별 스코프 배선: browse=read, download(file/zip/progress=read, start/cancel=write),
  upload(start/cancel=write, progress=read), settings(GET/folders/test=read, PUT/keys=admin).
- 키 관리 엔드포인트(admin):
  - `POST /api/settings/keys` → 생성(원문 1회 반환)
  - `GET /api/settings/keys` → 메타 목록(원문/해시 제외)
  - `DELETE /api/settings/keys/{id}` → 폐기
- 키 원문은 저장하지 않고 sha256 해시만 config에 보관. 설정 응답에서 `api_token`/`api_keys` 제외.

## F3. SQLite 메타 스토어 + 태그 검색

- `services/meta_store.py` 신규: `files`/`file_tags` 스키마, WAL + busy_timeout, 파라미터라이즈드 쿼리.
- `get_file_index`가 listing 후 메타 upsert(best-effort, 실패해도 브라우징 무영향).
- `GET /api/browse/{folder}?tag=` 태그 필터 + 응답 `FileEntry.tags` 채움.
- `PUT /api/browse/{folder}/{filename}/tags`(write) 태그 치환. listing 전 파일에도 부여 가능.
- 업로드 완료 시 업로더(`uploaded_by`) best-effort 기록.
- 리뷰 지적 반영(MEDIUM): 태그 개수/길이 상한(`≤50개, 각 ≤64자`), `first_seen_at` backfill.

---

## 독립 리뷰 결과 및 조치

| 심각도 | 지적 | 조치 |
|---|---|---|
| HIGH | 압축 응답에서 Content-Length 불일치로 잘림/행 | `open_upstream`에 `Accept-Encoding: identity` |
| MEDIUM | 태그 입력 무제한(자원 남용) | `TagUpdate` 상한(50개/64자) → 초과 422 |
| MEDIUM | 단일 SQLite 커넥션 쓰기 경합 | WAL + `busy_timeout=5000` |
| MEDIUM | upload-first 파일의 `first_seen_at` NULL 고정 | upsert에서 `COALESCE` backfill |
| LOW×2 | current_identity/zip 파일명 | 무해 확인, 조치 불요 |

리뷰가 확인한 안전성: 인증 라우팅 누락 없음, 스트리밍 커넥션 누수 없음(모든 경로 aclose),
SQL 인젝션 없음(전부 파라미터 바인딩), 이전 코드리뷰 6개 수정 모두 유지.

## 신규 테스트 (백엔드 +25)

- `test_meta_store.py` — upsert/태그 왕복, 보존, listing 전 태깅, 업로더, first_seen backfill, 미초기화 예외
- `test_auth.py` — 마스터/키/미상 토큰 스코프 해석
- `test_routers.py` — Range 206, 스코프 401/403, 키 생성·목록·폐기·응답제외, 태그 설정·필터·권한·상한
- `conftest.py` — 메타 DB 격리(config 디렉터리와 분리)

## 범위 밖(문서화만)
- presigned URL / S3 게이트웨이 병행, 다중 uvicorn 워커 공유 상태, 파일 삭제/rename API.
