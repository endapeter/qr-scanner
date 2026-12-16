"""Import hanzi-server's qr_database.zip: student roster + passport photos.

The zip comes from hanzi-server's admin page (/api/download/qr-zip) and holds:

    roster.json            {"version": 1, "students": [{first_name, surname,
                            other_names, student_id, student_year,
                            passport_picture}, ...]}   (newer exports only)
    images/<name>          original uploads, named <uniqid>.<ext>
    images/compressed/<name>  smaller JPEG copies with the same names
    pdfs/<student_id>.pdf  ignored here

Photos are saved to public/photos/<name> so they still match the
``passport_picture`` in each printed QR code. The compressed copy is used
when there is one. Photos already on disk are left alone.
"""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import PurePosixPath
from typing import IO, Any

from . import database
from .config import Config

_PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png"}
# The photo names hanzi-server generates (uniqid + extension). Anything else
# is skipped, which also rules out path tricks inside the zip.
_SAFE_NAME = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9._-]{0,127}$")
_MAX_PHOTO_BYTES = 25 * 1024 * 1024
_MAX_ROSTER_BYTES = 20 * 1024 * 1024


class RosterImportError(ValueError):
    """The upload isn't a usable qr_database.zip."""


def import_zip(stream: IO[bytes]) -> dict[str, Any]:
    try:
        archive = zipfile.ZipFile(stream)
    except zipfile.BadZipFile as exc:
        raise RosterImportError("That file isn't a zip. Upload qr_database.zip from the hanzi admin page.") from exc

    with archive:
        students = _read_roster(archive)
        photos_added, photos_existing = _extract_photos(archive)

    added = updated = 0
    if students:
        added, updated = database.upsert_students(students)

    have_photo = {p.name for p in Config.PHOTOS_DIR.iterdir() if p.is_file()} if Config.PHOTOS_DIR.exists() else set()
    missing_photo = sorted(
        f"{s.get('first_name', '')} {s.get('surname', '')} ({s.get('student_id', '')})".strip()
        for s in students
        if str(s.get("passport_picture") or "") not in have_photo
    )

    if not students and not photos_added and not photos_existing:
        raise RosterImportError("No roster.json or photos found in that zip.")

    return {
        "roster_found": bool(students),
        "students_added": added,
        "students_updated": updated,
        "roster_total": database.roster_count(),
        "photos_added": photos_added,
        "photos_already_present": photos_existing,
        "students_missing_photo": missing_photo,
    }


def _read_roster(archive: zipfile.ZipFile) -> list[dict[str, Any]]:
    try:
        info = archive.getinfo("roster.json")
    except KeyError:
        return []
    if info.file_size > _MAX_ROSTER_BYTES:
        raise RosterImportError("roster.json is unexpectedly large.")
    try:
        data = json.loads(archive.read(info).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RosterImportError("roster.json in the zip couldn't be read.") from exc
    students = data.get("students") if isinstance(data, dict) else data
    if not isinstance(students, list):
        raise RosterImportError("roster.json has no student list.")
    return [s for s in students if isinstance(s, dict) and str(s.get("student_id") or "").strip()]


def _extract_photos(archive: zipfile.ZipFile) -> tuple[int, int]:
    # name -> zip member; a compressed copy wins over the original.
    chosen: dict[str, zipfile.ZipInfo] = {}
    for info in archive.infolist():
        if info.is_dir():
            continue
        parts = PurePosixPath(info.filename.replace("\\", "/")).parts
        if len(parts) < 2 or parts[0] != "images":
            continue
        is_compressed = len(parts) == 3 and parts[1] == "compressed"
        if len(parts) != 2 and not is_compressed:
            continue
        name = parts[-1]
        if not _SAFE_NAME.match(name) or PurePosixPath(name).suffix.lower() not in _PHOTO_EXTENSIONS:
            continue
        if info.file_size > _MAX_PHOTO_BYTES:
            continue
        if is_compressed or name not in chosen:
            chosen[name] = info

    Config.PHOTOS_DIR.mkdir(parents=True, exist_ok=True)
    added = existing = 0
    for name, info in chosen.items():
        target = Config.PHOTOS_DIR / name
        if target.exists():
            existing += 1
            continue
        tmp = target.with_suffix(target.suffix + ".part")
        with archive.open(info) as src, open(tmp, "wb") as dst:
            remaining = _MAX_PHOTO_BYTES
            while chunk := src.read(1024 * 1024):
                remaining -= len(chunk)
                if remaining < 0:
                    break
                dst.write(chunk)
        if remaining < 0:
            tmp.unlink(missing_ok=True)
            continue
        tmp.replace(target)
        added += 1
    return added, existing
