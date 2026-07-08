"""백그라운드 업로드/다운로드 작업 관리."""

import asyncio
import glob
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, Dict, List, Optional
from uuid import uuid4

from ..models import AppConfig, TaskState
from . import meta_store, seaweed_client

_TASK_TTL = 3600.0  # 종료된 작업 보관 시간(초)
_TERMINAL = ("completed", "cancelled", "failed")


class TaskManager:
    def __init__(self) -> None:
        self._tasks: Dict[str, TaskState] = {}
        self._cancel_flags: Dict[str, threading.Event] = {}
        self._finished_at: Dict[str, float] = {}
        self._lock = threading.RLock()

    def get(self, task_id: str) -> Optional[TaskState]:
        with self._lock:
            return self._tasks.get(task_id)

    def snapshot(self, task_id: str) -> Optional[TaskState]:
        """락 안에서 깊은 복사본을 떠 직렬화 중 워커 스레드와의 경쟁을 차단."""
        with self._lock:
            state = self._tasks.get(task_id)
            return state.model_copy(deep=True) if state is not None else None

    def _update(self, task_id: str, **kwargs) -> None:
        with self._lock:
            state = self._tasks.get(task_id)
            if state is None:
                return
            for k, v in kwargs.items():
                setattr(state, k, v)
            if kwargs.get("status") in _TERMINAL:
                self._finished_at[task_id] = time.time()

    def _evict_stale(self) -> None:
        now = time.time()
        with self._lock:
            stale = [tid for tid, ts in self._finished_at.items() if now - ts > _TASK_TTL]
            for tid in stale:
                self._tasks.pop(tid, None)
                self._cancel_flags.pop(tid, None)
                self._finished_at.pop(tid, None)

    def _new_task(self, task_type: str) -> str:
        self._evict_stale()
        task_id = uuid4().hex
        with self._lock:
            self._tasks[task_id] = TaskState(task_id=task_id, task_type=task_type)
            self._cancel_flags[task_id] = threading.Event()
        return task_id

    # ── 공통 실행 루프 ────────────────────────────────────────────────────────

    def _run_task(
        self,
        task_id: str,
        cfg: AppConfig,
        items: list,
        worker: Callable,
        label: Callable[[object], str],
        on_complete: Optional[Callable[[], None]] = None,
    ) -> None:
        """worker(item) -> (ok: bool, err: str, was_skipped: bool)."""
        total = len(items)
        self._update(task_id, status="running", total=total)
        if total == 0:
            self._update(task_id, status="completed")
            if on_complete:
                on_complete()
            return

        cancel = self._cancel_flags[task_id]
        completed = failed = skipped = 0
        errors: List[str] = []
        start = time.time()

        with ThreadPoolExecutor(max_workers=cfg.max_workers) as pool:
            futures = {pool.submit(worker, item): item for item in items}
            for future in as_completed(futures):
                if cancel.is_set():
                    pool.shutdown(wait=False, cancel_futures=True)
                    self._update(task_id, status="cancelled")
                    return

                ok, err, was_skipped = future.result()
                if ok:
                    if was_skipped:
                        skipped += 1
                    else:
                        completed += 1
                else:
                    failed += 1
                    if len(errors) < 50:
                        errors.append("{}: {}".format(label(futures[future]), err))

                elapsed = time.time() - start
                rate = (completed + failed + skipped) / elapsed if elapsed > 0 else 0
                self._update(
                    task_id, completed=completed, failed=failed, skipped=skipped,
                    rate=round(rate, 1), elapsed=round(elapsed, 1), errors=list(errors),
                )

        self._update(task_id, status="completed")
        if on_complete:
            on_complete()

    # ── Upload ──────────────────────────────────────────────────────────────

    def start_upload(
        self, cfg: AppConfig, local_dir: str, remote_dir: str, pattern: str,
        uploaded_by: str = "",
    ) -> str:
        task_id = self._new_task("upload")
        t = threading.Thread(
            target=self._run_upload,
            args=(task_id, cfg, local_dir, remote_dir, pattern, uploaded_by),
            daemon=True,
        )
        t.start()
        return task_id

    def _run_upload(
        self, task_id: str, cfg: AppConfig, local_dir: str, remote_dir: str, pattern: str,
        uploaded_by: str = "",
    ) -> None:
        files = sorted(f for f in glob.glob(os.path.join(local_dir, pattern)) if os.path.isfile(f))
        names = [os.path.basename(f) for f in files]

        def on_complete() -> None:
            seaweed_client.invalidate_cache(remote_dir)
            try:  # 메타 스토어 미초기화/오류는 업로드 성공에 영향 주지 않음
                meta_store.mark_uploaded(remote_dir, names, uploaded_by)
            except Exception:
                pass

        self._run_task(
            task_id, cfg, files,
            worker=lambda fp: seaweed_client.upload_single_file(cfg, fp, remote_dir) + (False,),
            label=lambda fp: os.path.basename(fp),
            on_complete=on_complete,
        )

    # ── Download ────────────────────────────────────────────────────────────

    def start_download(
        self, cfg: AppConfig, remote_dir: str, local_dir: str,
        category: Optional[str], skip_existing: bool, filenames: List[str],
    ) -> str:
        task_id = self._new_task("download")
        t = threading.Thread(
            target=self._run_download,
            args=(task_id, cfg, remote_dir, local_dir, skip_existing, filenames),
            daemon=True,
        )
        t.start()
        return task_id

    def _run_download(
        self, task_id: str, cfg: AppConfig, remote_dir: str, local_dir: str,
        skip_existing: bool, filenames: List[str],
    ) -> None:
        os.makedirs(local_dir, exist_ok=True)
        self._run_task(
            task_id, cfg, filenames,
            worker=lambda fn: seaweed_client.download_single_file(cfg, remote_dir, fn, local_dir, skip_existing),
            label=lambda fn: fn,
        )

    # ── Cancel ──────────────────────────────────────────────────────────────

    def cancel(self, task_id: str) -> bool:
        with self._lock:
            flag = self._cancel_flags.get(task_id)
        if flag:
            flag.set()
            return True
        return False

    # ── SSE ─────────────────────────────────────────────────────────────────

    async def stream_progress(self, task_id: str):
        while True:
            state = self.snapshot(task_id)
            if state is None:
                yield 'data: {"error": "task not found"}\n\n'
                return
            yield "data: {}\n\n".format(state.model_dump_json())
            if state.status in _TERMINAL:
                return
            await asyncio.sleep(0.5)


task_manager = TaskManager()
