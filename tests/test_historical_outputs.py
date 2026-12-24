import xml.etree.ElementTree as ET
from pathlib import Path

from raiplaysound_cli.archive_repair import repair_archive
from raiplaysound_cli.models import ProgramDetails
from raiplaysound_cli.outputs import generate_rss_feed


def test_historical_feed_preserves_every_file_and_identity(tmp_path: Path) -> None:
    cache = tmp_path / ".metadata-cache.tsv"
    cache.write_text("ep-1\t20240101\t1\tRepeated\n", encoding="utf-8")
    for name in (
        "Show - 2024-01-01 - Repeated.mp3",
        "Show - 2024-01-01 - Repeated.m4a",
        "legacy.mp3",
    ):
        (tmp_path / name).write_bytes(b"audio")
    details = ProgramDetails("show", "Show", "RAI", "", "https://example.test", "")
    feed = generate_rss_feed(tmp_path, "show", details.page_url, cache, "", details)
    first = feed.read_bytes()
    items = ET.parse(feed).findall("./channel/item")
    assert len(items) == 3
    assert len({item.findtext("guid") for item in items}) == 3
    generate_rss_feed(tmp_path, "show", details.page_url, cache, "", details)
    assert feed.read_bytes() == first


def test_archive_recovery_uses_only_unique_local_titles(tmp_path: Path) -> None:
    archive = tmp_path / ".download-archive.txt"
    archive.write_bytes(b"raiplaysound ep-old\n\xff\x00")
    (tmp_path / ".metadata-cache.tsv").write_text(
        "ep-new\t20240102\t1\tNew\n"
        "ep-amb1\t20240103\t1\tAmbiguous\n"
        "ep-amb2\t20240103\t1\tAmbiguous\n",
        encoding="utf-8",
    )
    (tmp_path / "Show - 2024-01-02 - New.mp3").write_bytes(b"audio")
    (tmp_path / "Show - 2024-01-03 - Ambiguous.mp3").write_bytes(b"audio")
    repair_archive(archive, apply=True)
    assert archive.read_bytes() == b"raiplaysound ep-old\nraiplaysound ep-new\n"
    repair_archive(archive, apply=True)
    assert len(list(tmp_path.glob(".archive-backup-*"))) == 1


def test_feed_keeps_historical_id_when_upstream_cache_is_gone(tmp_path: Path) -> None:
    cache = tmp_path / ".metadata-cache.tsv"
    cache.write_text("ep-old\t20240101\t1\tOld\n", encoding="utf-8")
    (tmp_path / "Show - 2024-01-01 - Old.mp3").write_bytes(b"audio")
    details = ProgramDetails("show", "Show", "RAI", "", "https://example.test", "")
    feed = generate_rss_feed(tmp_path, "show", details.page_url, cache, "", details)
    cache.write_text("", encoding="utf-8")
    generate_rss_feed(tmp_path, "show", details.page_url, cache, "", details)
    item = ET.parse(feed).find("./channel/item")
    assert item is not None
    assert item.findtext("guid") == "ep-old"
    assert item.findtext("title") == "Old"


def test_local_regeneration_never_fetches_assets(monkeypatch, tmp_path: Path) -> None:
    from raiplaysound_cli import outputs

    def unexpected(*_args, **_kwargs):
        raise AssertionError("Local regeneration attempted a network request")

    monkeypatch.setattr(outputs, "fetch_program_details", unexpected)
    monkeypatch.setattr(outputs, "fetch_show_title", unexpected)
    monkeypatch.setattr(outputs, "http_get_bytes", unexpected)
    show = tmp_path / "show"
    show.mkdir()
    (show / "legacy.mp3").write_bytes(b"audio")
    outputs.generate_local_outputs(tmp_path, rss=True, playlist=True, index=True)
    assert (show / "feed.xml").exists()
    assert (show / "playlist.m3u").exists()
    assert (tmp_path / "index.html").exists()


def test_date_alone_does_not_assign_episode_id(tmp_path: Path) -> None:
    cache = tmp_path / ".metadata-cache.tsv"
    cache.write_text("ep-old\t20240101\t1\tOld\n", encoding="utf-8")
    (tmp_path / "Show - 2024-01-01 - Different.mp3").write_bytes(b"audio")
    details = ProgramDetails("show", "Show", "RAI", "", "https://example.test", "")
    feed = generate_rss_feed(tmp_path, "show", details.page_url, cache, "", details)
    item = ET.parse(feed).find("./channel/item")
    assert item is not None
    assert item.findtext("guid") != "ep-old"
    assert item.findtext("title") == "Different"


def test_existing_guid_is_reserved_when_new_file_is_added(tmp_path: Path) -> None:
    details = ProgramDetails("show", "Show", "RAI", "", "https://example.test", "")
    cache = tmp_path / ".metadata-cache.tsv"
    original = "Show - 2024-01-01 - Title.m4a"
    (tmp_path / original).write_bytes(b"audio")
    feed = generate_rss_feed(tmp_path, "show", details.page_url, cache, "", details)
    old_guid = ET.parse(feed).findtext("./channel/item/guid")
    (tmp_path / "Show - 2024-01-01 - Title.mp3").write_bytes(b"audio")
    generate_rss_feed(tmp_path, "show", details.page_url, cache, "", details)
    items = ET.parse(feed).findall("./channel/item")
    guid_by_name = {
        item.find("enclosure").get("url"): item.findtext("guid")  # type: ignore[union-attr]
        for item in items
    }
    assert guid_by_name[(tmp_path / original).resolve().as_uri()] == old_guid


def test_malformed_existing_feed_does_not_block_repair(tmp_path: Path) -> None:
    from raiplaysound_cli.outputs import _existing_feed_items

    feed = tmp_path / "feed.xml"
    feed.write_bytes(b'<?xml version="1.0" encoding="INVALID"?><rss/>')
    assert _existing_feed_items(tmp_path) == {}
    feed.write_text(
        '<rss><channel><item><guid>ep</guid><enclosure url="http://[bad/file.mp3"/>'
        "</item></channel></rss>"
    )
    assert _existing_feed_items(tmp_path) == {}


def test_corrupt_program_info_does_not_block_local_outputs(tmp_path: Path) -> None:
    from raiplaysound_cli import outputs

    show = tmp_path / "show"
    show.mkdir()
    (show / ".program-info.json").write_bytes(b"\xff\x00")
    (show / "legacy.mp3").write_bytes(b"audio")
    outputs.generate_local_outputs(tmp_path, rss=True, playlist=True, index=True)
    assert (show / "feed.xml").exists()
    assert (tmp_path / "index.html").exists()
