"""Conservative repair of complete archive records without touching audio."""

import contextlib
import os
import re
import stat
import tempfile
from pathlib import Path
from typing import Iterator

from .file_lock import acquire_file_lock

RECORD = re.compile(rb"raiplaysound ([A-Za-z0-9_-]+)\r?\n")


@contextlib.contextmanager
def archive_lock(path: Path, *, timeout: float = 10.0) -> Iterator[None]:
    """Serialize cooperating writers using a separate, persistent lock file."""
    with acquire_file_lock(path.with_suffix(".lock"), timeout=timeout):
        yield


def repair_archive(path: Path, *, apply: bool = False) -> str:
    """Keep complete valid records and recover unambiguous cached local IDs."""
    if apply:
        with archive_lock(path):
            return _repair_archive(path, apply=True)
    return _repair_archive(path, apply=False)


def _repair_archive(path: Path, *, apply: bool) -> str:
    original = path.read_bytes() if path.exists() else b""
    records = []
    seen = set()
    for line in original.splitlines(keepends=True):
        match = RECORD.fullmatch(line)
        if match and match[1] not in seen:
            seen.add(match[1])
            records.append(b"raiplaysound " + match[1] + b"\n")
    # Recover only exact, unique title matches from the local metadata cache.
    # A date alone cannot identify an episode.
    from .episodes import load_metadata_cache
    from .outputs import (
        AUDIO_SUFFIXES,
        DATE_IN_NAME_RE,
        _existing_feed_items,
        _filename_title,
        _metadata_date,
        _title_key,
    )

    def dates_agree(audio: Path, episode_id: str) -> bool:
        filename_date = DATE_IN_NAME_RE.search(audio.name)
        entry = metadata.get(episode_id)
        cached_date = _metadata_date(entry.upload_date) if entry else None
        return not filename_date or not cached_date or filename_date[1] == cached_date

    metadata = load_metadata_cache(path.parent / ".metadata-cache.tsv")
    by_title: dict[str, list[str]] = {}
    for episode_id, entry in metadata.items():
        by_title.setdefault(_title_key(entry.title), []).append(episode_id)
    candidates: dict[Path, set[str]] = {}
    for audio in path.parent.iterdir():
        if audio.is_file() and audio.suffix.lower() in AUDIO_SUFFIXES:
            ids = by_title.get(_title_key(_filename_title(audio)), [])
            if len(ids) == 1 and dates_agree(audio, ids[0]):
                candidates.setdefault(audio, set()).add(ids[0])
    # Historical feeds can retain genuine Rai IDs after the cache expires.
    for name, (guid, _title, _date) in _existing_feed_items(path.parent).items():
        audio_path = path.parent / name
        if (
            audio_path.is_file()
            and audio_path.suffix.lower() in AUDIO_SUFFIXES
            and re.fullmatch(r"[0-9a-fA-F]{8,}(?:-[0-9a-fA-F]+)*", guid)
            and dates_agree(audio_path, guid)
        ):
            candidates.setdefault(audio_path, set()).add(guid)
    matches: dict[str, list[Path]] = {}
    for audio, candidate_ids in candidates.items():
        if len(candidate_ids) == 1:
            matches.setdefault(next(iter(candidate_ids)), []).append(audio)
    for episode_id, files in sorted(matches.items()):
        encoded = episode_id.encode("utf-8")
        record = b"raiplaysound " + encoded + b"\n"
        if len(files) == 1 and RECORD.fullmatch(record) and encoded not in seen:
            seen.add(encoded)
            records.append(record)
    cleaned = b"".join(records)
    if cleaned == original:
        return f"Archive already valid: {path}" if path.exists() else f"No archive: {path}"
    if not records:
        raise ValueError(f"No complete valid records; refusing to replace {path}")
    if not apply:
        return f"Would repair {path}: {len(records)} valid records"
    if not path.exists():
        replace_bytes(path, cleaned)
        return f"Created {path} from local records"
    with tempfile.NamedTemporaryFile(
        dir=path.parent, prefix=".archive-backup-", delete=False
    ) as backup:
        backup.write(original)
        backup.flush()
        os.fsync(backup.fileno())
        backup_path = backup.name
    if Path(backup_path).read_bytes() != original:
        raise OSError("Archive backup verification failed")
    replace_bytes(path, cleaned)
    return f"Repaired {path}; backup: {backup_path}"


def replace_bytes(path: Path, data: bytes) -> None:
    """Write in the destination directory and replace after flushing."""
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".archive-", delete=False) as handle:
        temp = Path(handle.name)
        try:
            mode = (
                stat.S_IMODE(path.stat().st_mode)
                if path.exists()
                else (0o600 if path.name.startswith(".") else 0o644)
            )
            os.fchmod(handle.fileno(), mode)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)
