"""Photo upload and download for the Coins page."""

from __future__ import annotations

import os
import tempfile
from datetime import timedelta
from http import HTTPStatus
from pathlib import Path

from aiohttp import web
from homeassistant.components.http import KEY_HASS, HomeAssistantView
from homeassistant.components.http.auth import async_sign_path
from homeassistant.util import dt as dt_util

from .ai import MAX_AI_PHOTOS, AiError
from .backup import BackupError
from .const import DOMAIN, PCGS_LOGO_URL, STATIC_URL
from .report import build_report

MAX_PHOTO_BYTES = 8 * 1024 * 1024
# A backup is the catalog plus up to six photos of up to 8 MB per item.
MAX_BACKUP_BYTES = 8 * 1024 * 1024 * 1024
CHUNK = 1024 * 1024
THUMB_SIZES = {200, 400}


def _make_thumb(src: Path, dest: Path, size: int) -> None:
    """Small JPEG of a photo, turned upright, kept next to the photo."""
    from PIL import Image, ImageOps  # Pillow ships with Home Assistant

    with Image.open(src) as img:
        img = ImageOps.exif_transpose(img)
        img.thumbnail((size, size))
        dest.parent.mkdir(parents=True, exist_ok=True)
        img.convert("RGB").save(dest, "JPEG", quality=82)


def _catalog(request: web.Request):
    hass = request.app[KEY_HASS]
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries[0].runtime_data if entries else None


class CoinPhotoView(HomeAssistantView):
    """GET serves a photo (signed URLs work), POST stores one (admins only)."""

    url = "/api/coin_catalog/photo/{coin_id}/{slot}"
    name = "api:coin_catalog:photo"
    requires_auth = True

    async def get(self, request: web.Request, coin_id: str, slot: str) -> web.StreamResponse:
        catalog = _catalog(request)
        path = catalog.photo_path(coin_id, slot) if catalog else None
        hass = request.app[KEY_HASS]
        if path is None or not await hass.async_add_executor_job(path.exists):
            return web.Response(status=HTTPStatus.NOT_FOUND)
        size = request.query.get("w", "")
        if size.isdigit() and int(size) in THUMB_SIZES:
            thumb = path.parent / "thumbs" / f"{path.stem}-{size}.jpg"

            def fresh() -> bool:
                return thumb.exists() and thumb.stat().st_mtime >= path.stat().st_mtime

            if not await hass.async_add_executor_job(fresh):
                try:
                    await hass.async_add_executor_job(_make_thumb, path, thumb, int(size))
                except OSError:
                    return web.FileResponse(path, headers={"Cache-Control": "no-cache"})
            path = thumb
        return web.FileResponse(path, headers={"Cache-Control": "no-cache"})

    async def post(self, request: web.Request, coin_id: str, slot: str) -> web.Response:
        if not request["hass_user"].is_admin:
            # Signed in, but not an administrator: 403, so the page can tell
            # this apart from an expired sign-in (401).
            return web.Response(status=HTTPStatus.FORBIDDEN)
        catalog = _catalog(request)
        if catalog is None or catalog.photo_path(coin_id, slot) is None:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        reader = await request.multipart()
        part = await reader.next()
        if part is None:
            return web.Response(status=HTTPStatus.BAD_REQUEST)
        content = bytearray()
        while chunk := await part.read_chunk():
            content.extend(chunk)
            if len(content) > MAX_PHOTO_BYTES:
                return web.Response(status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        if not (content.startswith((b"\xff\xd8", b"\x89PNG")) or content[8:12] == b"WEBP"):
            return web.Response(status=HTTPStatus.UNSUPPORTED_MEDIA_TYPE, text="Use a JPEG, PNG or WebP photo")
        await catalog.add_photo(coin_id, slot, bytes(content))
        return self.json({"ok": True})


class CoinReportView(HomeAssistantView):
    """The inventory report as a page to print or save as PDF."""

    url = "/api/coin_catalog/report"
    name = "api:coin_catalog:report"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        catalog = _catalog(request)
        if catalog is None:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        hass = request.app[KEY_HASS]
        q = request.query

        def photo_url(coin_id: str, slot: str) -> str:
            return async_sign_path(
                hass, f"/api/coin_catalog/photo/{coin_id}/{slot}?w=200", timedelta(hours=12)
            )

        html = build_report(
            list(catalog.data["coins"].values()),
            catalog.spot,
            group=q.get("group", "year"),
            include_sold=q.get("sold") == "1",
            photos=q.get("photos", "1") == "1",
            show_location=q.get("location") == "1",
            prepared_for=(q.get("for") or "").strip()[:80] or None,
            include_pcgs=q.get("pcgs") == "1",
            pcgs_logo_url=PCGS_LOGO_URL if await hass.async_add_executor_job(catalog.pcgs_logo_file) else None,
            photo_url=photo_url,
            logo_url=f"{STATIC_URL}/logo.webp",
            today=dt_util.now().date(),
        )
        return web.Response(
            text=html,
            content_type="text/html",
            headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"},
        )


class CoinPcgsLogoView(HomeAssistantView):
    """PCGS's logo for the PCGS credit, when the owner has added the file.

    PCGS's agreement asks for its logo (Exhibit A) beside its data. The app
    doesn't ship it; the owner puts the file PCGS gives them in
    config/coin_catalog/ as pcgs_logo.png (or .svg, .jpg, .webp). It is a
    public logo, so the picture is served without a sign-in, like the app's
    own logo.
    """

    url = PCGS_LOGO_URL
    name = "api:coin_catalog:pcgs_logo"
    requires_auth = False

    async def get(self, request: web.Request) -> web.StreamResponse:
        catalog = _catalog(request)
        hass = request.app[KEY_HASS]
        path = await hass.async_add_executor_job(catalog.pcgs_logo_file) if catalog else None
        if path is None:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        types = {".png": "image/png", ".svg": "image/svg+xml", ".jpg": "image/jpeg", ".webp": "image/webp"}
        headers = {"Cache-Control": "no-cache", "Content-Type": types[path.suffix], "X-Content-Type-Options": "nosniff"}
        if path.suffix == ".svg":
            # An SVG can hold script; keep it to a picture.
            headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
        return web.FileResponse(path, headers=headers)


def _temp_file(hass) -> Path:
    """A new empty file in Home Assistant's config folder, for a backup on its way."""
    folder = Path(hass.config.path("coin_catalog", "tmp"))
    folder.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="backup-", suffix=".zip", dir=folder)
    os.close(fd)
    return Path(name)


class CoinBackupView(HomeAssistantView):
    """GET: the whole catalog with photos as one zip file (administrators)."""

    url = "/api/coin_catalog/backup"
    name = "api:coin_catalog:backup"
    requires_auth = True

    async def get(self, request: web.Request) -> web.StreamResponse:
        if not request["hass_user"].is_admin:
            return web.Response(status=HTTPStatus.FORBIDDEN)
        catalog = _catalog(request)
        if catalog is None:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        hass = request.app[KEY_HASS]
        path = await hass.async_add_executor_job(_temp_file, hass)
        try:
            await catalog.write_backup(path)
            size = (await hass.async_add_executor_job(path.stat)).st_size
            day = dt_util.now().date().isoformat()
            resp = web.StreamResponse(
                headers={
                    "Content-Type": "application/zip",
                    "Content-Disposition": f'attachment; filename="coin-catalog-backup-{day}.zip"',
                    "Content-Length": str(size),
                    "Cache-Control": "no-store",
                }
            )
            await resp.prepare(request)
            fh = await hass.async_add_executor_job(path.open, "rb")
            try:
                while chunk := await hass.async_add_executor_job(fh.read, CHUNK):
                    await resp.write(chunk)
            finally:
                await hass.async_add_executor_job(fh.close)
            await resp.write_eof()
            return resp
        finally:
            await hass.async_add_executor_job(lambda: path.unlink(missing_ok=True))


class CoinRestoreView(HomeAssistantView):
    """POST a backup zip to bring it back into the catalog (administrators)."""

    url = "/api/coin_catalog/restore"
    name = "api:coin_catalog:restore"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        if not request["hass_user"].is_admin:
            return web.Response(status=HTTPStatus.FORBIDDEN)
        catalog = _catalog(request)
        if catalog is None:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        hass = request.app[KEY_HASS]
        reader = await request.multipart()
        part = await reader.next()
        if part is None:
            return web.Response(status=HTTPStatus.BAD_REQUEST, text="No file was sent")
        path = await hass.async_add_executor_job(_temp_file, hass)
        try:
            fh = await hass.async_add_executor_job(path.open, "wb")
            size = 0
            try:
                while chunk := await part.read_chunk(CHUNK):
                    size += len(chunk)
                    if size > MAX_BACKUP_BYTES:
                        return web.Response(status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
                    await hass.async_add_executor_job(fh.write, chunk)
            finally:
                await hass.async_add_executor_job(fh.close)
            try:
                counts = await catalog.restore_backup(path, replace=request.query.get("replace") == "1")
            except BackupError as err:
                return web.Response(status=HTTPStatus.BAD_REQUEST, text=str(err))
            return self.json(counts)
        finally:
            await hass.async_add_executor_job(lambda: path.unlink(missing_ok=True))


class CoinAiPhotoView(HomeAssistantView):
    """POST photos (up to six) for the AI to read; nothing is kept.

    Form fields: one or more "file" parts, and optional "title". The photos
    are copied small for the AI and deleted when it answers.
    """

    url = "/api/coin_catalog/ai_photo"
    name = "api:coin_catalog:ai_photo"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        if not request["hass_user"].is_admin:
            return web.Response(status=HTTPStatus.FORBIDDEN)
        catalog = _catalog(request)
        if catalog is None:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        reader = await request.multipart()
        uploads: list[bytes] = []
        title: str | None = None
        while (part := await reader.next()) is not None:
            if part.name == "title":
                title = (await part.text())[:200]
                continue
            if part.name != "file" or len(uploads) >= MAX_AI_PHOTOS:
                await part.release()
                continue
            content = bytearray()
            while chunk := await part.read_chunk():
                content.extend(chunk)
                if len(content) > MAX_PHOTO_BYTES:
                    return web.Response(status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            if not (content.startswith((b"\xff\xd8", b"\x89PNG")) or content[8:12] == b"WEBP"):
                return web.Response(status=HTTPStatus.UNSUPPORTED_MEDIA_TYPE, text="Use a JPEG, PNG or WebP photo")
            uploads.append(bytes(content))
        if not uploads:
            return web.Response(status=HTTPStatus.BAD_REQUEST, text="No photo was sent")
        try:
            result = await catalog.ai_read_photos(uploads, None, title)
        except AiError as err:
            return self.json({"error": str(err)}, status_code=HTTPStatus.BAD_GATEWAY)
        return self.json(result)
