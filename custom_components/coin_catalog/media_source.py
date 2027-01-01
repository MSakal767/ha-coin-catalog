"""Coin Catalog photos as a media source.

Home Assistant's AI Task reads attached photos through media sources, so the
photos the app sends to the AI are served here. Browsing shows each item's
photos under Media > Coin Catalog.
"""

from __future__ import annotations

import re

from homeassistant.components.media_player import BrowseError, MediaClass
from homeassistant.components.media_source import BrowseMediaSource, MediaSource, MediaSourceItem, PlayMedia, Unresolvable
from homeassistant.core import HomeAssistant

from .ai import tmp_dir
from .const import AI_TMP_DIR, DOMAIN

_TMP_ID = re.compile(rf"^{AI_TMP_DIR}/([0-9a-f]{{24}})/(\d)\.jpg$")
_PHOTO_ID = re.compile(r"^photo/([\w-]{1,64})/([a-z_]+)$")


async def async_get_media_source(hass: HomeAssistant) -> MediaSource:
    return CoinPhotoSource(hass)


class CoinPhotoSource(MediaSource):
    name = "Coin Catalog"

    def __init__(self, hass: HomeAssistant) -> None:
        super().__init__(DOMAIN)
        self.hass = hass

    def _catalog(self):
        entries = self.hass.config_entries.async_loaded_entries(DOMAIN)
        return entries[0].runtime_data if entries else None

    async def async_resolve_media(self, item: MediaSourceItem) -> PlayMedia:
        ident = item.identifier or ""
        if match := _TMP_ID.match(ident):
            path = tmp_dir(self.hass) / match.group(1) / f"{match.group(2)}.jpg"
            if not await self.hass.async_add_executor_job(path.is_file):
                raise Unresolvable("That photo copy is gone")
            return PlayMedia(f"/api/{DOMAIN}/none", "image/jpeg", path=path)
        catalog = self._catalog()
        if catalog and (match := _PHOTO_ID.match(ident)):
            path = catalog.photo_path(match.group(1), match.group(2))
            if path and await self.hass.async_add_executor_job(path.is_file):
                return PlayMedia(f"/api/{DOMAIN}/photo/{match.group(1)}/{match.group(2)}", "image/jpeg", path=path)
        raise Unresolvable("Unknown Coin Catalog photo")

    async def async_browse_media(self, item: MediaSourceItem) -> BrowseMediaSource:
        catalog = self._catalog()
        if catalog is None:
            raise BrowseError("Coin Catalog is not set up")
        ident = item.identifier or ""
        coins = catalog.data["coins"]
        if ident.startswith("item/"):
            coin_id = ident.removeprefix("item/")
            coin = coins.get(coin_id)
            if coin is None:
                raise BrowseError("Unknown item")
            children = [
                BrowseMediaSource(
                    domain=DOMAIN, identifier=f"photo/{coin_id}/{slot}", media_class=MediaClass.IMAGE,
                    media_content_type="image/jpeg", title=slot.replace("_", " ").capitalize(),
                    can_play=True, can_expand=False, thumbnail=f"/api/{DOMAIN}/photo/{coin_id}/{slot}?w=200",
                )
                for slot in coin.get("photos") or []
            ]
            return BrowseMediaSource(
                domain=DOMAIN, identifier=ident, media_class=MediaClass.DIRECTORY, media_content_type="",
                title=coin.get("title") or "Item", can_play=False, can_expand=True,
                children=children, children_media_class=MediaClass.IMAGE,
            )
        children = [
            BrowseMediaSource(
                domain=DOMAIN, identifier=f"item/{coin_id}", media_class=MediaClass.DIRECTORY,
                media_content_type="", title=coin.get("title") or coin_id, can_play=False, can_expand=True,
            )
            for coin_id, coin in sorted(coins.items(), key=lambda kv: str(kv[1].get("title") or ""))
            if coin.get("photos")
        ]
        return BrowseMediaSource(
            domain=DOMAIN, identifier="", media_class=MediaClass.DIRECTORY, media_content_type="",
            title="Coin Catalog", can_play=False, can_expand=True,
            children=children, children_media_class=MediaClass.DIRECTORY,
        )
