# SeaweedFS Manager

SeaweedFS Filer를 데이터레이크로 활용하기 위한 파일 업로드/다운로드 도구.
토큰 인증이 적용된 Web UI와 CLI 스크립트 두 가지 방식을 제공한다.

## 주요 기능

- **Web UI** — 브라우저 기반 파일 탐색/미리보기, 업로드, 다운로드
  - **클라이언트 PC로 직접 다운로드** — 단일 파일 또는 카테고리/폴더 단위 **스트리밍 ZIP**
  - **서버에 저장** — 백엔드 서버 디스크로 백그라운드 대량 다운로드 (SSE 실시간 진행률)
  - 카테고리 필터, 파일명 검색, 이미지 미리보기
- **토큰 인증 + 스코프** — Bearer 토큰(또는 SSE/다운로드용 `?token=` 쿼리). API 키별
  `read`/`write`/`admin` 스코프 부여·폐기(마스터 토큰은 전체 권한)
- **파일 메타/태그** — SQLite 메타 스토어에 태그·업로더 영속, 태그 기반 검색
- **단일 파일 스트리밍 + HTTP Range** — 대용량 파일 무버퍼 전송, 부분/이어받기 지원
- **보안** — 경로 격리(서버 저장 경로), 폴더/파일명/`filer_url`/정규식 검증, 허용목록, CORS 제한
  - 비-ASCII(한글) 파일명 다운로드 안전 처리(RFC 5987), 스트리밍 ZIP 파일 수 상한
- **CLI 스크립트** — 커맨드라인 기반 대량 병렬 업로드/다운로드, 실패 파일 재시도, 이어받기
- 멀티스레드 병렬 처리, 파일 인덱스 캐시(TTL) + 커넥션 풀링

## 기술 스택

| 구성 요소 | 기술 |
|---|---|
| CLI 스크립트 | Python 3.10+, requests |
| Web Backend | FastAPI, uvicorn, httpx, pydantic v2 |
| Web Frontend | React 19, TypeScript, Vite, MUI |
| 스토리지 | SeaweedFS Filer |
| 테스트 | pytest + respx (backend), Vitest + Testing Library (frontend) |

## 프로젝트 구조

```
seaweedFS_module/
├── config.json.example                  # 설정 파일 예시
├── pyproject.toml                       # 메타데이터, 의존성, pytest 설정
├── requirements.txt / requirements.lock # Python 의존성
├── start.sh                             # Web UI 실행 스크립트
├── .github/workflows/ci.yml             # CI (pytest + vitest/build)
│
├── seaweed_upload_to_seaweedfs.py       # CLI: 로컬 -> SeaweedFS 업로드
├── seaweed_download_from_seaweedfs.py   # CLI: SeaweedFS -> 로컬 다운로드
├── organize_cases.py                    # 전처리: tar.gz 분류/압축해제
│
├── backend/                             # Web UI 백엔드 (FastAPI)
│   ├── main.py                          # 앱 엔트리포인트, CORS, lifespan
│   ├── config.py                        # config.json 캐시/원자적 저장/토큰
│   ├── models.py                        # Pydantic 스키마
│   ├── auth.py                          # 토큰 인증 의존성
│   ├── security.py                      # 경로/파일명/폴더/filer_url/정규식 검증 헬퍼
│   ├── routers/                         # API 엔드포인트
│   │   ├── browse.py  upload.py  download.py  settings.py
│   │   └── _common.py                   # 공용 오류매핑·폴더/파일명 검증·Content-Disposition
│   ├── services/
│   │   ├── seaweed_client.py            # Filer HTTP 클라이언트, 캐시, ZIP 스트림
│   │   └── task_manager.py             # 백그라운드 업/다운로드 태스크 + SSE
│   └── tests/                           # pytest 스위트
│
└── frontend/                            # Web UI 프론트엔드 (React + Vite)
    └── src/{api,pages,components,test}/
```

## 설치

### 사전 요구사항

- Python 3.10+
- Node.js 20+ (Web UI 사용 시)
- SeaweedFS Filer 접근 가능

### Python 의존성 설치 (uv 권장)

```bash
uv sync
# 또는
python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
```

### 프론트엔드 빌드 (Web UI 사용 시)

```bash
cd frontend && npm install && npm run build
```

> `frontend/dist/`가 존재하면 백엔드가 자동으로 SPA 정적 파일을 서빙한다.

## 설정

`config.json`은 최초 실행 시 자동 생성되며, **API 토큰도 이때 자동 생성되어 콘솔 로그에 1회 출력**된다.
예시로 시작하려면:

```bash
cp config.json.example config.json
```

| 항목 | 설명 | 기본값 |
|---|---|---|
| `filer_url` | SeaweedFS Filer 주소 (http/https) | `""` |
| `api_token` | API 인증 토큰 (미설정 시 자동 생성) | 자동 |
| `max_workers` | 동시 업로드/다운로드 스레드 수 | 16 |
| `retry_count` | 실패 시 재시도 횟수 (≥1) | 3 |
| `page_size` | Web UI 파일 목록 페이지 크기 | 100 |
| `list_page_size` | Filer 목록 조회 단위 | 1000 |
| `timeout` | HTTP 요청 타임아웃(초) | 30 |
| `folders` | 접근 허용 폴더 목록 | `["accept","non_accept"]` |
| `download_base_dir` | **서버 저장** 다운로드 허용 루트(경로 격리) | `""` (제한 없음) |
| `upload_base_dir` | 업로드 소스 허용 루트(경로 격리) | `""` (제한 없음) |
| `cors_origins` | CORS 허용 origin | localhost:5173, :8889 |
| `allowed_filer_hosts` | `filer_url` 허용 호스트(빈 값=제한 없음, SSRF 위험) | `[]` |
| `category_regex` | 파일명→카테고리 추출 정규식 (저장 시 유효성 검증) | `^([A-Z]+_\d+)` |
| `db_path` | 메타 스토어 SQLite 경로(빈 값=config 옆 `swm_meta.db`) | `""` |
| `api_keys` | 스코프별 API 키(해시 저장, `/api/settings/keys`로 관리) | `[]` |

### 환경 변수

| 변수 | 설명 | 기본값 |
|---|---|---|
| `SWM_CONFIG_PATH` | config.json 경로 재정의 (테스트/배포 격리) | 프로젝트 루트 |
| `SWM_DB_PATH` | 메타 스토어 SQLite 경로 재정의 (`db_path`보다 우선) | config 옆 |
| `SWM_HOST` | 바인딩 호스트 | `0.0.0.0` |
| `SWM_PORT` | 포트 | `8889` |
| `SWM_RELOAD` | 자동 리로드(개발용) | `false` |

## 사용법 (Web UI)

```bash
./start.sh                  # 개발 모드 (프론트/백엔드 동시)
# 또는 백엔드만 (프론트엔드 빌드 필요)
uv run seaweed-server
```

- Backend: http://localhost:8889 · Frontend(dev): http://localhost:5173

### 인증

1. 서버 최초 기동 로그에서 `[config] 생성된 API 토큰: ...` 값을 복사
2. Web UI **Settings** 페이지의 "API Token" 필드에 입력·저장 (브라우저 localStorage에 저장)
3. 이후 모든 요청에 `Authorization: Bearer <token>` 자동 주입.
   브라우저 네이티브 다운로드/이미지/SSE는 헤더를 못 실으므로 `?token=` 쿼리로 인증된다.

> **스코프 키(자동화/외부 연동):** 마스터 토큰은 전체 권한(`admin`)이다. 외부 클라이언트에는
> `POST /api/settings/keys`로 `read`/`write` 스코프만 부여한 키를 발급해 쓰라(원문은 생성 시 1회만
> 반환되며 서버에는 해시만 저장). 폐기는 `DELETE /api/settings/keys/{id}`.

### 다운로드: 두 가지 방식

| 방식 | 저장 위치 | 진입점 |
|---|---|---|
| **내 PC로 다운로드** | 브라우저(클라이언트 PC) | BrowsePage 행별 버튼·전체/카테고리 ZIP, 미리보기 다운로드, DownloadPage "내 PC로 ZIP" |
| **서버에 저장** | 백엔드 서버 디스크(`Server Save Path`) | DownloadPage "서버에 다운로드" (백그라운드 태스크 + SSE 진행률) |

> ⚠️ "서버에 저장"의 경로는 **백엔드 서버의 디스크 경로**이지 내 PC가 아니다.

## API 개요

모든 `/api/*` 는 토큰 인증 필요. 괄호는 필요한 스코프.

| 메서드·경로 | 설명 |
|---|---|
| `GET /api/settings` (read) · `PUT /api/settings` (admin) | 설정 조회/수정 (토큰/키는 응답에 미노출) |
| `GET /api/settings/test` · `/folders` (read) | 연결 테스트 / 허용 폴더 |
| `POST /api/settings/keys` · `GET` · `DELETE /keys/{id}` (admin) | API 키 생성(원문 1회)/목록/폐기 |
| `GET /api/browse/{folder}` (read) | 파일 목록 (page·category·search·**tag**, 응답에 tags 포함) |
| `GET /api/browse/{folder}/stats` (read) | 카테고리 통계 |
| `GET /api/browse/{folder}/preview/{filename}` (read) | 이미지 미리보기 스트리밍 프록시 |
| `PUT /api/browse/{folder}/{filename}/tags` (write) | 파일 태그 치환 (≤50개, 각 ≤64자) |
| `POST /api/upload/start` (write) · `.../{id}/progress` (read) · `.../{id}/cancel` (write) | 업로드 태스크·SSE·취소 |
| `POST /api/download/start` (write) · `.../{id}/progress` (read) · `.../{id}/cancel` (write) | 서버 저장 다운로드·SSE·취소 |
| `GET /api/download/file/{folder}/{filename}` (read) | **단일 파일 스트리밍 다운로드** (HTTP Range/이어받기, 한글 RFC 5987, `..` 거부) |
| `GET /api/download/zip?remote_dir=&category=` (read) | **카테고리/전체 스트리밍 ZIP 다운로드** (파일 수 상한 5000, 초과 시 400) |

## 테스트 & CI

```bash
# 백엔드 (Python 3.10+ 필요; cancel_futures 등)
pip install pytest pytest-asyncio respx
SWM_CONFIG_PATH=/tmp/swm-test.json pytest backend/tests -q

# 프론트엔드
cd frontend && npm test          # vitest run
cd frontend && npm run build     # 타입체크 + 빌드
```

GitHub Actions(`.github/workflows/ci.yml`)가 push·PR 시 두 스위트와 빌드를 실행한다.

## CLI 스크립트

### 업로드

```bash
python3 seaweed_upload_to_seaweedfs.py
```

스크립트 디렉토리 하위 대상 폴더를 SeaweedFS Filer에 병렬 업로드. 실패는 `upload_fail_{폴더}.txt`에 기록.

### 다운로드

```bash
python3 seaweed_download_from_seaweedfs.py            # 기본 ./download
python3 seaweed_download_from_seaweedfs.py -o /data/output
python3 seaweed_download_from_seaweedfs.py -f <folder>
python3 seaweed_download_from_seaweedfs.py -w 32
```

| 옵션 | 기본값 | 설명 |
|---|---|---|
| `-o`, `--output` | `./download` | 다운로드 저장 경로 |
| `-f`, `--folder` | 전체 | 특정 원격 폴더만 |
| `-w`, `--workers` | `16` | 동시 스레드 수 |

### 전처리 - tar.gz 분류

```bash
python3 organize_cases.py
```

tar.gz 아카이브를 카테고리별로 분류/압축해제하여 업로드 전 데이터를 정리한다.

## 보안 주의사항 (네트워크 노출 배포)

- **경로 격리는 기본 비활성**이다. 서버 저장(`download_base_dir`)·업로드(`upload_base_dir`) 기준 디렉터리를 반드시 설정한 뒤 노출하라. 미설정 시 임의 디렉터리 접근이 가능하다.
- **`filer_url` 허용목록(`allowed_filer_hosts`)도 기본 비활성**이다. 미설정 시 인증된 사용자가 내부망/메타데이터 주소를 filer로 지정해 SSRF를 유발할 수 있으니, 신뢰 호스트를 지정하라.
- 위 두 항목이 비어 있으면 **서버 기동 시 경고 로그**(`[security] ...`)가 출력된다. 노출 배포 전 이 경고가 사라지도록 설정하라.
- `SWM_RELOAD`는 운영에서 끈다(기본 off). config.json 쓰기가 리로드를 유발해 진행 중 전송이 끊길 수 있다.
- 태스크 상태는 메모리에만 존재하므로 재시작 시 진행 이력이 사라진다.
- 토큰이 `?token=` 쿼리로 전달되는 경로가 있어 액세스 로그/브라우저 히스토리에 남을 수 있다.

## 트러블슈팅

- **Cannot assign requested address** — 포트 고갈. `max_workers` 또는 CLI `-w`로 스레드 수를 줄인다.
- **SeaweedFS 연결 실패** — `curl -s http://<FILER_HOST>:8888/` 로 확인. Web UI는 Settings → Test Connection.
- **401 Unauthorized** — Settings에 올바른 API 토큰을 입력했는지 확인(서버 기동 로그의 토큰).
- **실패 파일 재처리(CLI)** — `upload_fail_*.txt` / `download_fail_*.txt`의 파일만 재처리.
