from pathlib import Path

from raiplaysound_cli.archive_repair import repair_archive


def test_binary_archive_repair(tmp_path: Path) -> None:
    archive = tmp_path / ".download-archive.txt"
    original = b"raiplaysound ep-1\nraiplaysound ep-1\n\xff\x00"
    archive.write_bytes(original)
    repair_archive(archive)
    assert archive.read_bytes() == original
    repair_archive(archive, apply=True)
    assert archive.read_bytes() == b"raiplaysound ep-1\n"
    assert next(tmp_path.glob(".archive-backup-*")).read_bytes() == original
    repair_archive(archive, apply=True)
    assert len(list(tmp_path.glob(".archive-backup-*"))) == 1


def test_archive_recovery_without_existing_archive(tmp_path: Path) -> None:
    archive = tmp_path / ".download-archive.txt"
    (tmp_path / ".metadata-cache.tsv").write_text("ep-new\t20240102\t1\tNew\n", encoding="utf-8")
    (tmp_path / "Show - 2024-01-02 - New.mp3").write_bytes(b"audio")
    repair_archive(archive)
    assert not archive.exists()
    repair_archive(archive, apply=True)
    assert archive.read_bytes() == b"raiplaysound ep-new\n"


def test_concurrent_archive_updates_preserve_all_ids(tmp_path: Path) -> None:
    from concurrent.futures import ThreadPoolExecutor

    from raiplaysound_cli.downloads import _append_archive_entry

    archive = tmp_path / ".download-archive.txt"
    ids = [f"ep-{index}" for index in range(30)]
    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(lambda episode_id: _append_archive_entry(archive, episode_id), ids))
    assert set(archive.read_text(encoding="utf-8").splitlines()) == {
        f"raiplaysound {episode_id}" for episode_id in ids
    }


def test_archive_lock_timeout_and_reacquisition(tmp_path: Path) -> None:
    import pytest

    from raiplaysound_cli.archive_repair import archive_lock

    archive = tmp_path / ".download-archive.txt"
    with archive_lock(archive):
        with pytest.raises(TimeoutError):
            with archive_lock(archive, timeout=0.1):
                raise AssertionError("lock unexpectedly acquired")
    with archive_lock(archive, timeout=0):
        pass


def test_conflicting_feed_and_cache_ids_are_not_recovered(tmp_path: Path) -> None:
    import xml.etree.ElementTree as ET

    archive = tmp_path / ".download-archive.txt"
    archive.write_bytes(b"raiplaysound ep-old\n\xff")
    (tmp_path / ".metadata-cache.tsv").write_text("ep-new\t20240101\t1\tNew\n")
    name = "Show - 2024-01-01 - New.mp3"
    (tmp_path / name).write_bytes(b"audio")
    rss = ET.Element("rss")
    item = ET.SubElement(ET.SubElement(rss, "channel"), "item")
    ET.SubElement(item, "guid").text = "abcdef12"
    ET.SubElement(item, "enclosure", url=name)
    ET.ElementTree(rss).write(tmp_path / "feed.xml")
    repair_archive(archive, apply=True)
    assert archive.read_bytes() == b"raiplaysound ep-old\n"


def test_recurring_title_with_different_date_is_not_recovered(tmp_path: Path) -> None:
    import xml.etree.ElementTree as ET

    archive = tmp_path / ".download-archive.txt"
    archive.write_bytes(b"raiplaysound ep-old\n\xff")
    (tmp_path / ".metadata-cache.tsv").write_text("abcdef12\t20261224\t1\tChristmas\n")
    name = "Show - 2024-12-24 - Christmas.mp3"
    (tmp_path / name).write_bytes(b"audio")
    rss = ET.Element("rss")
    item = ET.SubElement(ET.SubElement(rss, "channel"), "item")
    ET.SubElement(item, "guid").text = "abcdef12"
    ET.SubElement(item, "enclosure", url=name)
    ET.ElementTree(rss).write(tmp_path / "feed.xml")
    repair_archive(archive, apply=True)
    assert archive.read_bytes() == b"raiplaysound ep-old\n"


def test_matching_date_recovers_cached_id(tmp_path: Path) -> None:
    archive = tmp_path / ".download-archive.txt"
    (tmp_path / ".metadata-cache.tsv").write_text("ep-new\t20261224\t1\tChristmas\n")
    (tmp_path / "Show - 2026-12-24 - Christmas.mp3").write_bytes(b"audio")
    repair_archive(archive, apply=True)
    assert archive.read_bytes() == b"raiplaysound ep-new\n"
