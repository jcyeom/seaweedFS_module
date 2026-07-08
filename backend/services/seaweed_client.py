"""SeaweedFS Filer HTTP 클라이언트."""

import asyncio
import functools
import os
import re
import time
import zipfile
from collections import defaultdict
from typing import AsyncIterator, Dict, List, Optional, Tuple

import httpx

from ..models import AppConfig, FileEntry, CategoryStat
from . import meta_store


@functools.lru_cache(maxsize=32)
def _compile(pattern: str) -> "re.Pattern[str]":
    return re.compile(pattern)


def extract_category(filename: str, pattern: str = r"^([A-Z]+_\d+)") -> str:
    m = _compile(pattern).match(filename)
    return m.group(1) if m else "unknown"


# ── 재사용 AsyncClient (main lifespan에서 생성/종료) ────────────────────────────

_async_client: Optional[httpx.AsyncClient] = None


def get_async_client() -> httpx.AsyncClient:
    global _async_client
    if _async_client is None:
        _async_client = httpx.AsyncClient()
    return _async_client


async def close_async_client() -> None:
    global _async_client
    if _async_client is not None:
        await _async_client.aclose()
        _async_client = None


# ── 메모리 캐시 ──────────────────────────────────────────────────────────────

class _FolderCache:
    def __init__(self) -> None:
        self.entries: List[FileEntry] = []
        self.by_category: Dict[str, List[int]] = {}
        self.updated_at: float = 0.0


_cache: Dict[str, _FolderCache] = {}
_cache_locks: Dict[str, asyncio.Lock] = {}
_CACHE_TTL = 60.0


def invalidate_cache(folder: Optional[str] = None) -> None:
    if folder:
        _cache.pop(folder, None)
    else:
        _cache.clear()


def _folder_lock(folder: str) -> asyncio.Lock:
    lock = _cache_locks.get(folder)
    if lock is None:
        lock = asyncio.Lock()
        _cache_locks[folder] = lock
    return lock


def _is_fresh(fc: Optional[_FolderCache]) -> bool:
    return fc is not None and (time.time() - fc.updated_at) < _CACHE_TTL


# ── 파일 목록 ────────────────────────────────────────────────────────────────

async def _fetch_all_files(cfg: AppConfig, folder: str) -> List[FileEntry]:
    entries: List[FileEntry] = []
    last = ""
    client = get_async_client()
    while True:
        resp = await client.get(
            f"{cfg.filer_url}/{folder}/",
            params={"limit": cfg.list_page_size, "lastFileName": last},
            headers={"Accept": "application/json"},
            timeout=cfg.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        for e in data.get("Entries") or []:
            name = os.path.basename(e["FullPath"])
            entries.append(FileEntry(
                name=name,
                size=e.get("FileSize", 0),
                category=extract_category(name, cfg.category_regex),
            ))
        if not data.get("ShouldDisplayLoadMore"):
            break
        last = data.get("LastFileName", "")
        if not last:
            break
    return entries


async def get_file_index(cfg: AppConfig, folder: str) -> _FolderCache:
    cached = _cache.get(folder)
    if _is_fresh(cached):
        return cached

    # 폴더별 락: 캐시 미스 시 동시 재조회(썬더링 herd) 방지
    async with _folder_lock(folder):
        cached = _cache.get(folder)
        if _is_fresh(cached):
            return cached

        entries = await _fetch_all_files(cfg, folder)
        fc = _FolderCache()
        fc.entries = entries
        by_cat: Dict[str, List[int]] = defaultdict(list)
        for i, e in enumerate(entries):
            by_cat[e.category].append(i)
        fc.by_category = dict(by_cat)
        fc.updated_at = time.time()
        _cache[folder] = fc
        # 메타 스토어 동기화(best-effort: 실패해도 브라우징을 막지 않음)
        try:
            await asyncio.to_thread(meta_store.upsert_files, folder, entries)
        except Exception:
            pass
        return fc


async def list_files(
    cfg: AppConfig,
    folder: str,
    page: int = 1,
    page_size: int = 100,
    category: Optional[str] = None,
    search: Optional[str] = None,
    tag: Optional[str] = None,
) -> Tuple[List[FileEntry], int]:
    idx = await get_file_index(cfg, folder)

    if category:
        indices = idx.by_category.get(category, [])
        filtered = [idx.entries[i] for i in indices]
    else:
        filtered = idx.entries

    if search:
        search_lower = search.lower()
        filtered = [e for e in filtered if search_lower in e.name.lower()]

    if tag:
        try:
            names = await asyncio.to_thread(meta_store.names_with_tag, folder, tag)
        except Exception:
            names = set()
        filtered = [e for e in filtered if e.name in names]

    total = len(filtered)
    start = (page - 1) * page_size
    end = start + page_size
    page_entries = filtered[start:end]

    # 현재 페이지에 대해서만 태그를 채운다(불필요한 조회 최소화).
    try:
        tags_map = await asyncio.to_thread(
            meta_store.get_tags_map, folder, [e.name for e in page_entries]
        )
    except Exception:
        tags_map = {}
    if tags_map:
        page_entries = [
            e.model_copy(update={"tags": tags_map.get(e.name, [])}) for e in page_entries
        ]
    return page_entries, total


async def filenames_for_category(
    cfg: AppConfig, folder: str, category: Optional[str]
) -> List[str]:
    """카테고리 필터를 적용한 파일명 목록. (다운로드 시작 시 사용)"""
    idx = await get_file_index(cfg, folder)
    if category:
        indices = idx.by_category.get(category, [])
        return [idx.entries[i].name for i in indices]
    return [e.name for e in idx.entries]


async def get_stats(cfg: AppConfig, folder: str) -> Tuple[int, List[CategoryStat]]:
    idx = await get_file_index(cfg, folder)
    stats = [
        CategoryStat(category=cat, count=len(indices))
        for cat, indices in sorted(idx.by_category.items())
    ]
    return len(idx.entries), stats


# ── 단일 파일 작업 ───────────────────────────────────────────────────────────

async def proxy_image(cfg: AppConfig, folder: str, filename: str) -> Tuple[bytes, str]:
    """이미지 바이트와 Content-Type을 반환. 상류 오류는 httpx.HTTPStatusError로 전파."""
    client = get_async_client()
    resp = await client.get(f"{cfg.filer_url}/{folder}/{filename}", timeout=cfg.timeout)
    resp.raise_for_status()
    content_type = resp.headers.get("Content-Type") or "application/octet-stream"
    return resp.content, content_type


async def open_upstream(
    cfg: AppConfig, folder: str, filename: str, range_header: Optional[str] = None
) -> httpx.Response:
    """filer에 스트리밍 GET을 연다. 호출측이 resp.aclose() 책임을 진다.

    range_header가 있으면 그대로 전달해 filer의 부분 응답(206)을 지원한다.
    상태코드/헤더는 반환된 resp에서 읽고, 본문은 resp.aiter_bytes()로 흘려보낸다.
    """
    client = get_async_client()
    # identity 인코딩을 강제해 상류가 gzip/br로 압축하지 않도록 한다.
    # (그렇지 않으면 httpx가 본문을 해제하지만 Content-Length는 압축 크기라 불일치 발생)
    headers = {"Accept-Encoding": "identity"}
    if range_header:
        headers["Range"] = range_header
    req = client.build_request(
        "GET", f"{cfg.filer_url}/{folder}/{filename}", headers=headers, timeout=cfg.timeout
    )
    return await client.send(req, stream=True)


async def stream_upstream_body(resp: httpx.Response) -> AsyncIterator[bytes]:
    """열린 상류 응답의 본문을 청크로 흘려보내고 종료 시 커넥션을 닫는다."""
    try:
        async for chunk in resp.aiter_bytes():
            yield chunk
    finally:
        await resp.aclose()


# ── 브라우저 직접 다운로드 (스트리밍 ZIP) ────────────────────────────────────

# ZIP 한 번에 담을 수 있는 최대 파일 수(리소스 고갈 방지). 초과 시 라우터가 400.
MAX_ZIP_FILES = 5000


class _ZipBuffer:
    """비-seekable 파일류 객체. zipfile이 데이터 디스크립터 모드로 동작해
    전체 zip을 메모리에 담지 않고 청크 단위로 흘려보낼 수 있게 한다."""

    def __init__(self) -> None:
        self._chunks: List[bytes] = []

    def write(self, data: bytes) -> int:
        self._chunks.append(bytes(data))
        return len(data)

    def flush(self) -> None:
        pass

    def take(self) -> bytes:
        data = b"".join(self._chunks)
        self._chunks.clear()
        return data


async def stream_zip(
    cfg: AppConfig, remote_dir: str, filenames: List[str]
) -> AsyncIterator[bytes]:
    """filenames를 filer에서 받아 ZIP으로 묶어 청크 단위로 스트리밍한다.
    이미지(이미 압축)라 ZIP_STORED로 무압축 저장. 실패한 파일은 건너뛴다.

    각 파일은 스트리밍(aiter_bytes)으로 zip 엔트리에 흘려보내 전체를 메모리에
    올리지 않는다. 엔트리 이름은 basename으로 강제해 zip-slip을 방지한다."""
    client = get_async_client()
    buf = _ZipBuffer()
    zf = zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED)
    try:
        for fn in filenames:
            arcname = os.path.basename(fn)
            if not arcname:
                continue
            try:
                async with client.stream(
                    "GET", f"{cfg.filer_url}/{remote_dir}/{fn}", timeout=cfg.timeout
                ) as resp:
                    if resp.status_code != 200:
                        continue
                    with zf.open(arcname, "w") as entry:
                        async for chunk in resp.aiter_bytes():
                            entry.write(chunk)
                            piece = buf.take()
                            if piece:
                                yield piece
            except httpx.HTTPError:
                continue
            piece = buf.take()
            if piece:
                yield piece
    finally:
        zf.close()  # 중앙 디렉터리를 buf에 기록
    tail = buf.take()
    if tail:
        yield tail


async def test_connection(cfg: AppConfig) -> Tuple[bool, str]:
    if not cfg.filer_url:
        return False, "filer_url이 설정되지 않았습니다."
    try:
        client = get_async_client()
        resp = await client.get(cfg.filer_url, timeout=5)
        text = resp.text
        m = re.search(r"SeaweedFS Filer ([^<]+)", text)
        version = m.group(1).strip() if m else "unknown"
        return True, version
    except Exception as e:
        return False, str(e)


def upload_single_file(cfg: AppConfig, local_path: str, remote_dir: str) -> Tuple[bool, str]:
    """동기 업로드 (ThreadPoolExecutor용)."""
    filename = os.path.basename(local_path)
    url = f"{cfg.filer_url}/{remote_dir}/{filename}"
    err = "no attempts (retry_count=0)"
    for attempt in range(cfg.retry_count):
        try:
            with open(local_path, "rb") as f:
                resp = httpx.post(url, files={"file": (filename, f)}, timeout=cfg.timeout)
            if resp.status_code in (200, 201):
                return True, ""
            err = f"HTTP {resp.status_code}: {resp.text[:100]}"
        except Exception as e:
            err = str(e)
        if attempt < cfg.retry_count - 1:
            time.sleep(1)
    return False, err


def download_single_file(
    cfg: AppConfig, remote_dir: str, filename: str, local_dir: str, skip_existing: bool
) -> Tuple[bool, str, bool]:
    """동기 다운로드 (ThreadPoolExecutor용). 반환: (성공, 에러, 스킵여부)"""
    local_path = os.path.join(local_dir, filename)
    if skip_existing and os.path.exists(local_path):
        return True, "", True

    url = f"{cfg.filer_url}/{remote_dir}/{filename}"
    err = "no attempts (retry_count=0)"
    for attempt in range(cfg.retry_count):
        try:
            resp = httpx.get(url, timeout=cfg.timeout)
            if resp.status_code == 200:
                with open(local_path, "wb") as f:
                    f.write(resp.content)
                return True, "", False
            err = f"HTTP {resp.status_code}"
        except Exception as e:
            err = str(e)
        if attempt < cfg.retry_count - 1:
            time.sleep(1)
    return False, err, False
