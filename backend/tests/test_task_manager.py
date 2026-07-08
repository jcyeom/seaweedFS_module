"""task_manager: uuid / eviction / snapshot / _run_task 카운트 / 취소 / SSE."""

import time

from backend.models import AppConfig
from backend.services import task_manager as tmmod
from backend.services.task_manager import TaskManager

CFG = AppConfig(max_workers=2)


def _wait_terminal(tm, tid, timeout=2.0):
    end = time.time() + timeout
    while time.time() < end:
        st = tm.get(tid)
        if st and st.status in ("completed", "failed", "cancelled"):
            return st
        time.sleep(0.02)
    return tm.get(tid)


def test_task_id_is_full_uuid():
    tm = TaskManager()
    assert len(tm._new_task("upload")) == 32


def test_cancel_returns_bool():
    tm = TaskManager()
    tid = tm._new_task("upload")
    assert tm.cancel(tid) is True
    assert tm.cancel("nope") is False


def test_run_task_counts_completed_failed_skipped():
    tm = TaskManager()
    tid = tm._new_task("download")
    items = ["ok1", "ok2", "fail1", "skip1"]

    def worker(it):
        if it.startswith("ok"):
            return (True, "", False)
        if it.startswith("skip"):
            return (True, "", True)
        return (False, "boom", False)

    tm._run_task(tid, CFG, items, worker, label=lambda x: x)
    st = tm.get(tid)
    assert st.status == "completed"
    assert st.completed == 2 and st.failed == 1 and st.skipped == 1
    assert any("fail1: boom" == e for e in st.errors)


def test_run_task_cancel_stops_remaining_work():
    tm = TaskManager()
    tid = tm._new_task("download")
    tm._cancel_flags[tid].set()  # 시작 전에 취소 요청
    ran = []

    def worker(it):
        ran.append(it)
        return (True, "", False)

    # max_workers=1: 첫 작업만 실행되고 나머지는 취소되어야 함
    tm._run_task(tid, AppConfig(max_workers=1), ["a", "b", "c", "d", "e"], worker, label=lambda x: x)
    st = tm.get(tid)
    assert st.status == "cancelled"
    assert len(ran) < 5  # 남은 작업이 실제로 잘려나감(조기 종료)
    assert st.completed == 0


def test_run_task_empty_completes():
    tm = TaskManager()
    tid = tm._new_task("upload")
    called = []
    tm._run_task(tid, CFG, [], lambda it: (True, "", False), label=lambda x: x,
                 on_complete=lambda: called.append(1))
    assert tm.get(tid).status == "completed" and tm.get(tid).total == 0
    assert called == [1]  # on_complete 호출됨


def test_snapshot_is_deep_copy():
    tm = TaskManager()
    tid = tm._new_task("upload")
    tm._update(tid, completed=5, errors=["e1"])
    snap = tm.snapshot(tid)
    tm._update(tid, completed=9)
    assert snap.completed == 5  # 스냅샷은 이후 변경에 영향받지 않음
    assert tm.snapshot("missing") is None


def test_evict_stale_removes_old_terminal():
    tm = TaskManager()
    tid = tm._new_task("upload")
    tm._update(tid, status="completed")
    tm._finished_at[tid] = time.time() - (tmmod._TASK_TTL + 10)
    tm._evict_stale()
    assert tm.get(tid) is None and tid not in tm._cancel_flags


def test_start_upload_empty_dir(tmp_path):
    tm = TaskManager()
    tid = tm.start_upload(CFG, str(tmp_path), "accept", "*.jpg")
    st = _wait_terminal(tm, tid)
    assert st.status == "completed" and st.total == 0


async def test_stream_progress_error_frame():
    tm = TaskManager()
    gen = tm.stream_progress("nonexistent")
    frame = await gen.__anext__()
    assert '"error"' in frame


async def test_stream_progress_terminal_single_frame():
    tm = TaskManager()
    tid = tm._new_task("upload")
    tm._update(tid, status="completed")
    frames = [f async for f in tm.stream_progress(tid)]
    assert len(frames) == 1 and "completed" in frames[0]
