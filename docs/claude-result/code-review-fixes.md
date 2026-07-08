# 코드 리뷰 대응 결과 (security-hardening-and-tests)

/ code-review로 발견한 검증된 지적사항을 수정하고, 테스트를 추가한 뒤 전체
스위트로 검증했습니다. 백엔드 코드만 변경했으며(프론트엔드 무변경), 기존 동작과
테스트 계약을 깨지 않도록 처리했습니다.

- 대상 브랜치: `security-hardening-and-tests` (diff base: `main`)
- 위협 모델: 내부망/다중 사용자 노출 (인증은 통과한 사용자를 가정)

## 진행 상황

- [x] 지적사항 7건 수정 (백엔드 9개 파일, +190/-42)
- [x] 신규 테스트 7건 추가
- [x] 백엔드/프론트엔드 스위트 + 빌드 통과
- [x] 커밋 완료 — `e26d536` "Fix code-review findings: filename/regex validation, RFC5987, ZIP streaming"
- [x] README 보안/설정/API 섹션에 변경사항 반영
- [ ] 브랜치 push (미실행 — 요청 시 진행)

> 참고: `README.md`·`config.json.example`의 클라이언트 PC 다운로드 관련 문서 변경은
> 본 세션 이전부터 존재하던 작업트리 변경으로, 위 수정 커밋과 별도로 남아 있다.

## 검증 요약

| 항목 | 결과 |
|---|---|
| 백엔드 pytest | **89 passed** (신규 +7) |
| 프론트엔드 vitest | **29 passed** (7 files) |
| 프론트엔드 빌드 | **성공** (built in ~0.47s) |
| 잔여 `_checked_folder` 참조 | 없음 |

재현 명령:
```bash
SWM_CONFIG_PATH=/tmp/swm-test.json .venv/bin/python -m pytest backend/tests -q
cd frontend && npx vitest run && npm run build
```

## 변경 파일

```
backend/main.py                    | 기동 시 보안 경고
backend/routers/_common.py         | 공용 헬퍼(checked_folder/checked_filename/content_disposition)
backend/routers/browse.py          | 공용 헬퍼 사용 + preview 파일명 검증
backend/routers/download.py        | 공용 헬퍼 + 파일명 검증 + RFC5987 헤더 + ZIP 파일수 상한
backend/routers/settings.py        | category_regex 저장 시점 검증
backend/security.py                | validate_filename / validate_category_regex
backend/services/seaweed_client.py | stream_zip 스트리밍화 + MAX_ZIP_FILES
backend/tests/test_routers.py      | 신규 통합 테스트
backend/tests/test_security.py     | 신규 단위 테스트
```

---

## 지적사항별 대응

### 1. (수정) 한글/비-ASCII 파일명 다운로드 시 500 — `download.py`
**문제:** `Content-Disposition: attachment; filename="{filename}"` 에 파일명을 그대로
넣는데, Starlette는 응답 헤더를 latin-1로 인코딩한다. `한글.jpg` 같은 이름은
UnicodeEncodeError → 500. 이 프로젝트의 주 데이터가 한글 파일명이라 핵심 경로가 깨진다.
따옴표 포함 파일명도 헤더를 깨뜨린다.

**수정:** `_common.content_disposition()` 헬퍼를 추가해 RFC 5987/6266 형식으로 인코딩한다.
- ASCII 폴백(`filename="..."`) + `filename*=UTF-8''<percent-encoded>` 동시 제공
- 폴백에서 따옴표를 `_`로 치환해 헤더 파손 방지
- `/download/file/{...}` 와 `/download/zip` 두 경로에 적용

### 2. (수정) filename 경로 세그먼트 미검증 → 폴더 허용목록 우회 — `security.py` / 라우터
**문제:** `folder`만 허용목록으로 검증되고 `filename`은 그대로 filer URL에 붙어
`{filer_url}/{folder}/{filename}` 로 요청된다. `..`(인코딩 포함)로 허용 폴더 밖
filer 상위 네임스페이스에 접근 가능.

**수정:** `validate_filename()` 추가 — 빈 문자열, `.`/`..`, 경로 구분자(`/`,`\`),
널바이트를 거부. `download_file`·`preview_image` 두 라우터에서 `checked_filename()`으로
검증하여 400 반환.

### 3. (수정) `category_regex` 검증 부재 → browse 전체 500(영구) — `settings.py` / `security.py`
**문제:** 잘못된 정규식(예: `[`)이 검증 없이 `config.json`에 저장되면, 이후 모든
`/api/browse/*` 요청이 `re.compile` 에러로 500이 되고 lru_cache/디스크 영속성 때문에
재시작으로도 복구되지 않는다.

**수정:** `validate_category_regex()` 추가 — 저장 시점에 `re.compile`을 시도하고
실패 시 `ValidationError`. `put_settings`에서 `filer_url`과 함께 검증하여 400 반환.

### 4. (수정) 경로 격리·filer 허용목록이 기본 비활성 → 기동 경고 — `main.py`
**문제:** `download_base_dir`/`upload_base_dir` 기본값이 `""`라 경로 격리가 꺼져 있고,
`allowed_filer_hosts` 기본값이 `[]`라 SSRF 방어가 없다. PR의 핵심 강화 기능이 배포
기본값에서 무력화된 상태로, 조용히 넘어가면 운영자가 인지하기 어렵다.

**수정:** 기본값을 강제로 바꾸면 로컬 단독/내부 filer 사용을 깨뜨리므로, `lifespan`
기동 시 두 조건을 점검해 `logger.warning`으로 명시 경고한다(fail-loud). 격리를 원하면
config에서 기준 디렉터리/허용 호스트를 설정하도록 안내.

> 참고: 인증 자체는 견고하다 — `secrets.compare_digest` 상수시간 비교, 빈/누락 토큰
> 거부, 4개 라우터 모두 `Depends(require_token)` 적용, 응답에서 `api_token` 제외.

### 5. (수정) `stream_zip` 리소스 무제한 → OOM 가능 — `seaweed_client.py` / `download.py`
**문제:** 파일 개수/크기 상한이 없고 각 파일을 `resp.content`로 통째 메모리에 적재해,
큰 폴더의 ZIP 요청 한 번으로 프로세스 메모리를 고갈시킬 수 있다.

**수정:**
- 각 파일을 `client.stream(...)` + `aiter_bytes()`로 zip 엔트리에 흘려보내 전체
  버퍼링 제거(엔트리 이름은 `os.path.basename`으로 강제해 zip-slip 방어)
- `MAX_ZIP_FILES = 5000` 상한을 두고 초과 시 `/download/zip`에서 400 반환

### 6. (정리) `_checked_folder` 중복 제거 — `_common.py`
**문제:** 동일한 폴더 검증→400 래퍼가 `browse.py`/`download.py`에 반환 타입만 다르게
복붙되어 있었다.

**수정:** `routers/_common.py`로 `checked_folder()`(+`checked_filename`, `content_disposition`)
를 이전해 두 라우터가 공유하도록 통합.

---

## 기각한 후보 (오탐, 참고)

리뷰 과정에서 나왔으나 코드를 근거로 기각한 항목:

- **API 토큰 stdout 출력** — README에 명시된 의도된 토큰 전달 방식(기동 로그 복사).
  비교도 상수시간이라 취약점 아님.
- **stream_zip UnboundLocalError / 에러페이지 ZIP 삽입** — 예외 시 `continue`,
  비-200 status는 skip. 발생 불가.
- **다운로드 후 캐시 미무효화** — 다운로드는 filer 상태를 바꾸지 않으므로 무효화 불필요(정상).
- **태스크 실행 중 `cfg` 변조** — `update_config`는 객체를 in-place 수정하지 않고 새
  인스턴스로 교체하므로 실행 중 태스크에 영향 없음.
- **프론트 `zipUrl`/토큰 인코딩** — `URLSearchParams`/`encodeURIComponent` 정상 사용.

---

## 후속 제안 (이번 범위 밖)

- `filer_url` 허용목록이 설정돼도 호스트 문자열 비교만 하므로, 사설/링크로컬 IP
  리터럴 차단이나 DNS 리바인딩 방어는 별도 강화 여지가 있음(내부 filer 특성상
  트레이드오프 존재).
- 파일 인덱스 전체를 메모리에 적재하는 구조는 초대형 폴더에서 별도 부담이 될 수 있음.
