"""Full backup of the catalog as one zip file, and reading one back.

The zip holds catalog.json (coins and mint sets, goals, grading submissions,
value history and remembered package barcodes) and every photo, under
photos/<item id>/<slot>.jpg. Keys and settings stay in Home Assistant's own
settings and are not in the file.
When the catalog holds PCGS data, the zip also holds
PCGS-DATA-OWN-USE-ONLY.txt, since PCGS's agreement doesn't allow passing
its data to anyone else.

These functions do file work only, so they run in an executor job.
"""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from typing import Any

FORMAT = "coin-catalog-backup"
FORMAT_VERSION = 1
CATALOG_NAME = "catalog.json"
# Written when the catalog holds PCGS data: for the owner's use only.
PCGS_NOTICE_NAME = "PCGS-DATA-OWN-USE-ONLY.txt"
MAX_PHOTO_BYTES = 8 * 1024 * 1024
MAX_CATALOG_BYTES = 200 * 1024 * 1024
# Item, goal and submission ids the app makes are short hex strings.
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
PHOTO_RE = re.compile(r"^photos/([A-Za-z0-9_-]{1,40})/([a-z_]{1,20})\.jpg$")


class BackupError(ValueError):
    """The file isn't a Coin Catalog backup the app can read."""


def is_picture(content: bytes) -> bool:
    return content.startswith((b"\xff\xd8", b"\x89PNG")) or content[8:12] == b"WEBP"


def write_backup(target: Path, catalog: dict[str, Any], photo_dir: Path, slots: list[str]) -> int:
    """Write the zip to target. Returns how many photos went in."""
    photos = 0
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
        zf.writestr(CATALOG_NAME, json.dumps(catalog, ensure_ascii=False, indent=1))
        if catalog.get("pcgs_notice"):
            zf.writestr(PCGS_NOTICE_NAME, catalog["pcgs_notice"] + "\n")
        for coin_id, coin in catalog.get("coins", {}).items():
            for slot in coin.get("photos") or []:
                if slot not in slots:
                    continue
                path = photo_dir / coin_id / f"{slot}.jpg"
                if path.is_file():
                    # Photos are already compressed, so they go in as they are.
                    zf.write(path, f"photos/{coin_id}/{slot}.jpg", compress_type=zipfile.ZIP_STORED)
                    photos += 1
    return photos


def read_backup(source: Path, slots: list[str]) -> tuple[dict[str, Any], dict[tuple[str, str], bytes]]:
    """Read a backup zip: its catalog and its photos, checked.

    Only catalog.json and photos/<id>/<slot>.jpg are read; anything else in
    the zip is ignored. A photo that isn't a JPEG, PNG or WebP picture, or is
    over 8 MB, is skipped.
    """
    try:
        zf = zipfile.ZipFile(source)
    except (zipfile.BadZipFile, OSError) as err:
        raise BackupError("That file isn't a Coin Catalog backup (it isn't a zip file)") from err
    with zf:
        try:
            info = zf.getinfo(CATALOG_NAME)
        except KeyError as err:
            raise BackupError("That zip file isn't a Coin Catalog backup (it has no catalog.json)") from err
        if info.file_size > MAX_CATALOG_BYTES:
            raise BackupError("The backup's catalog is too large to read")
        try:
            catalog = json.loads(zf.read(info).decode("utf-8"))
        except (ValueError, UnicodeDecodeError, zipfile.BadZipFile, OSError) as err:
            raise BackupError("The backup's catalog.json can't be read") from err
        if not isinstance(catalog, dict) or catalog.get("format") != FORMAT:
            raise BackupError("That zip file isn't a Coin Catalog backup")
        if int(catalog.get("format_version") or 0) > FORMAT_VERSION:
            raise BackupError("This backup was made by a newer version of Coin Catalog. Update the app, then restore it")
        photos: dict[tuple[str, str], bytes] = {}
        for item in zf.infolist():
            match = PHOTO_RE.match(item.filename)
            if not match or match.group(2) not in slots or item.file_size > MAX_PHOTO_BYTES:
                continue
            try:
                with zf.open(item) as fh:
                    content = fh.read(MAX_PHOTO_BYTES + 1)
            except (zipfile.BadZipFile, OSError, RuntimeError):
                continue
            if len(content) <= MAX_PHOTO_BYTES and is_picture(content):
                photos[(match.group(1), match.group(2))] = content
    return catalog, photos
