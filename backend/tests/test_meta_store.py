"""meta_store: 태그/업로더 영속 + 태그 검색 단위 테스트."""

import pytest

from backend.models import FileEntry
from backend.services import meta_store


@pytest.fixture()
def store(tmp_path):
    meta_store.init_db(str(tmp_path / "meta.db"))
    yield meta_store
    meta_store.reset()


def _entries(*names):
    return [FileEntry(name=n, size=10, category="ABC_1") for n in names]


def test_upsert_and_tags_roundtrip(store):
    store.upsert_files("accept", _entries("a.jpg", "b.jpg"))
    assert store.set_tags("accept", "a.jpg", ["x", "y", "y", " z "]) == ["x", "y", "z"]
    assert store.get_tags_map("accept", ["a.jpg", "b.jpg"]) == {"a.jpg": ["x", "y", "z"]}
    assert store.names_with_tag("accept", "x") == {"a.jpg"}
    assert store.names_with_tag("accept", "none") == set()


def test_set_tags_before_listing_creates_row(store):
    # 아직 listing 안 된 파일에도 태그를 붙일 수 있어야 한다.
    store.set_tags("accept", "ghost.jpg", ["t"])
    assert store.names_with_tag("accept", "t") == {"ghost.jpg"}


def test_upsert_preserves_tags(store):
    store.upsert_files("accept", _entries("a.jpg"))
    store.set_tags("accept", "a.jpg", ["keep"])
    # 재-listing(사이즈 변경)이 태그를 덮어쓰지 않아야 한다.
    store.upsert_files("accept", [FileEntry(name="a.jpg", size=999, category="ABC_1")])
    assert store.names_with_tag("accept", "keep") == {"a.jpg"}
    assert store.get_meta("accept", "a.jpg")[0] == 999  # size 갱신은 됨


def test_mark_uploaded(store):
    store.mark_uploaded("accept", ["a.jpg"], "master")
    assert store.get_meta("accept", "a.jpg")[3] == "master"


def test_upsert_backfills_first_seen_for_upload_first_files(store):
    # 업로드가 먼저 행을 만든 경우(first_seen NULL) 이후 listing이 backfill 해야 함
    store.mark_uploaded("accept", ["a.jpg"], "master")
    assert store.get_meta("accept", "a.jpg")[2] is None  # first_seen_at
    store.upsert_files("accept", _entries("a.jpg"))
    assert store.get_meta("accept", "a.jpg")[2] is not None


def test_uninitialized_raises():
    meta_store.reset()
    with pytest.raises(RuntimeError):
        meta_store.names_with_tag("accept", "x")
