"""Import that updates instead of doubling, full backup and restore, quick values."""

import csv
import io
import json
import zipfile

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.coin_catalog.const import DOMAIN

JPEG = b"\xff\xd8\xff\xe0fakejpeg"


async def _setup(hass, options=None):
    entry = MockConfigEntry(domain=DOMAIN, title="Coin Catalog", data={}, options=options or {})
    entry.add_to_hass(hass)
    assert await async_setup_component(hass, "http", {})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


class Ws:
    def __init__(self, client):
        self.client = client
        self.n = 0

    async def __call__(self, type_, **kw):
        self.n += 1
        await self.client.send_json({"id": self.n, "type": f"coin_catalog/{type_}", **kw})
        msg = await self.client.receive_json()
        assert msg["success"], msg
        return msg["result"]


async def _coins(ws):
    return {c["id"]: c for c in (await ws("list"))["coins"]}


async def test_reimporting_an_export_updates_instead_of_doubling(hass: HomeAssistant, hass_ws_client):
    await _setup(hass)
    ws = Ws(await hass_ws_client(hass))
    # Two identical proof sets bought together: two items.
    first = (await ws("save_coin", coin={"title": "2024 Proof Set", "item_type": "Proof Set", "year": 2024, "price_paid": 35}))["coin_id"]
    second = (await ws("save_coin", coin={"title": "2024 Proof Set", "item_type": "Proof Set", "year": 2024, "price_paid": 35}))["coin_id"]
    morgan = (await ws("save_coin", coin={"title": "1921 Morgan", "grade": 63, "manual_value": 60, "notes": "from Dad"}))["coin_id"]
    exported = (await ws("export_csv", kind="all"))["csv"]

    result = await ws("import_csv", csv=exported)
    assert result == {"imported": 3, "added": 0, "updated": 3, "skipped": 0}
    coins = await _coins(ws)
    assert len(coins) == 3 and {first, second, morgan} == set(coins)

    # Edited in a spreadsheet: a changed value and an emptied cell come in.
    rows = list(csv.DictReader(io.StringIO(exported)))
    for row in rows:
        if row["id"] == morgan:
            row["manual_value"] = "75"
            row["notes"] = ""
    # A copied row with its id cleared is a new item; a copied row that kept
    # the same id is added as new too, so nothing is lost.
    extra = dict(rows[0], id="")
    again = dict(rows[1])
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows([*rows, extra, again])
    result = await ws("import_csv", csv=buf.getvalue())
    assert result["updated"] == 3 and result["added"] == 2
    coins = await _coins(ws)
    assert len(coins) == 5
    assert coins[morgan]["manual_value"] == 75 and "notes" not in coins[morgan]
    assert sum(1 for c in coins.values() if c["title"] == "2024 Proof Set") == 4


async def test_import_partial_columns_keeps_the_rest(hass: HomeAssistant, hass_ws_client):
    await _setup(hass)
    ws = Ws(await hass_ws_client(hass))
    coin_id = (await ws("save_coin", coin={"title": "1909-S VDB", "grade": 12, "storage_location": "Box 2", "price_paid": 900}))["coin_id"]
    result = await ws("import_csv", csv=f"id,storage_location\n{coin_id},Safe\n")
    assert result["updated"] == 1
    coin = (await _coins(ws))[coin_id]
    assert coin["storage_location"] == "Safe" and coin["grade"] == 12 and coin["price_paid"] == 900

    # Rows without an id are always added, even when they look the same.
    result = await ws("import_csv", csv="title,grade\n1909-S VDB,12\n1909-S VDB,12\n,\n")
    assert result == {"imported": 2, "added": 2, "updated": 0, "skipped": 1}


async def test_import_keeps_an_id_from_another_catalog(hass: HomeAssistant, hass_ws_client):
    await _setup(hass)
    ws = Ws(await hass_ws_client(hass))
    text = "id,title\nabcdef012345,Kept id\nnot-an-app-id,New id\n"
    assert (await ws("import_csv", csv=text))["added"] == 2
    coins = await _coins(ws)
    assert "abcdef012345" in coins and "not-an-app-id" not in coins
    assert (await ws("import_csv", csv=text)) == {"imported": 2, "added": 1, "updated": 1, "skipped": 0}


async def test_set_value(hass: HomeAssistant, hass_ws_client):
    await _setup(hass)
    ws = Ws(await hass_ws_client(hass))
    coin_id = (await ws("save_coin", coin={"title": "Morgan", "pcgs_number": "7172", "grade": 65}))["coin_id"]
    await ws("set_value", coin_id=coin_id, field="redbook_value", value=250)
    coin = (await _coins(ws))[coin_id]
    assert coin["redbook_value"] == 250 and coin["value_from"] == "redbook" and coin["pcgs_number"] == "7172"
    await ws("set_value", coin_id=coin_id, field="redbook_value", value=None)
    assert "redbook_value" not in (await _coins(ws))[coin_id]
    await ws.client.send_json({"id": 99, "type": "coin_catalog/set_value", "coin_id": coin_id, "field": "title", "value": 1})
    assert not (await ws.client.receive_json())["success"]


async def test_backup_and_restore(hass: HomeAssistant, hass_ws_client, hass_client):
    await _setup(hass)
    ws = Ws(await hass_ws_client(hass))
    client = await hass_client()
    goal = (await ws("save_set", name="Morgans", target=10))["set_id"]
    coin_id = (await ws("save_coin", coin={"title": "1921 Morgan", "set_id": goal, "manual_value": 60}))["coin_id"]
    twin_a = (await ws("save_coin", coin={"title": "2024 Proof Set", "item_type": "Proof Set"}))["coin_id"]
    twin_b = (await ws("save_coin", coin={"title": "2024 Proof Set", "item_type": "Proof Set"}))["coin_id"]
    form = aiohttp.FormData()
    form.add_field("file", JPEG, filename="a.jpg", content_type="image/jpeg")
    assert (await client.post(f"/api/coin_catalog/photo/{coin_id}/obverse", data=form)).status == 200
    sub = (await ws("save_submission", submission={"service": "NGC", "items": [{"coin_id": coin_id, "fee": 20}]}))["submission_id"]

    resp = await client.get("/api/coin_catalog/backup")
    assert resp.status == 200 and resp.headers["Content-Type"] == "application/zip"
    assert "attachment" in resp.headers["Content-Disposition"]
    data = await resp.read()
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        names = zf.namelist()
        assert f"photos/{coin_id}/obverse.jpg" in names
        content = json.loads(zf.read("catalog.json"))
    assert content["format"] == "coin-catalog-backup" and set(content["coins"]) == {coin_id, twin_a, twin_b}
    assert goal in content["sets"] and sub in content["submissions"]

    # Restoring onto the same catalog doubles nothing.
    async def restore(blob, replace=False):
        form = aiohttp.FormData()
        form.add_field("file", blob, filename="backup.zip", content_type="application/zip")
        return await client.post(f"/api/coin_catalog/restore{'?replace=1' if replace else ''}", data=form)

    resp = await restore(data)
    assert resp.status == 200, await resp.text()
    counts = await resp.json()
    assert counts["added"] == 0 and counts["kept"] == 3 and counts["photos"] == 0
    assert len(await _coins(ws)) == 3

    # Delete things, change one, then restore: deleted ones come back with
    # their photo, goal and submission; the changed one stays as it is now.
    await ws("delete_coin", coin_id=coin_id)
    await ws("delete_set", set_id=goal)
    await ws("delete_submission", submission_id=sub)
    await ws("set_value", coin_id=twin_a, field="manual_value", value=99)
    counts = await (await restore(data)).json()
    assert counts["added"] == 1 and counts["kept"] == 2 and counts["photos"] == 1 and counts["goals"] == 1 and counts["submissions"] == 1
    coins = await _coins(ws)
    assert coins[coin_id]["set_id"] == goal and coins[coin_id]["photos"] == ["obverse"]
    assert coins[twin_a]["manual_value"] == 99
    resp = await client.get(f"/api/coin_catalog/photo/{coin_id}/obverse")
    assert resp.status == 200 and (await resp.read()) == JPEG
    snap = await ws("list")
    assert snap["submissions"][0]["items"][0]["coin_id"] == coin_id

    # Replace: the backup's copy wins for items in both.
    counts = await (await restore(data, replace=True)).json()
    assert counts["replaced"] == 3
    assert "manual_value" not in (await _coins(ws))[twin_a]

    # Not a backup.
    resp = await restore(b"not a zip")
    assert resp.status == 400 and "isn't a Coin Catalog backup" in await resp.text()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("catalog.json", json.dumps({"format": "something else"}))
    assert (await restore(buf.getvalue())).status == 400


async def test_restore_ignores_unsafe_entries(hass: HomeAssistant, hass_ws_client, hass_client, tmp_path):
    await _setup(hass)
    ws = Ws(await hass_ws_client(hass))
    client = await hass_client()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("catalog.json", json.dumps({
            "format": "coin-catalog-backup", "format_version": 1,
            "coins": {
                "aaaaaaaaaaaa": {"title": "Good", "pcgs_value": 10, "pcgs_link": "https://evil.example/x", "photos": ["obverse"]},
                "../../etc": {"title": "Bad id"},
                "bbbbbbbbbbbb": {"notitle": True},
            },
            "sets": {"s1": {"name": "Goal"}},
            "history": [{"d": "2025-01-01", "v": 1, "c": 2}, {"d": "nope", "v": 1, "c": 1}],
        }))
        zf.writestr("photos/aaaaaaaaaaaa/obverse.jpg", JPEG)
        zf.writestr("photos/aaaaaaaaaaaa/reverse.jpg", b"not a picture")
        zf.writestr("photos/../../evil.jpg", JPEG)
        zf.writestr("photos/aaaaaaaaaaaa/secret.jpg", JPEG)
    form = aiohttp.FormData()
    form.add_field("file", buf.getvalue(), filename="b.zip")
    resp = await client.post("/api/coin_catalog/restore", data=form)
    counts = await resp.json()
    assert counts["added"] == 1 and counts["skipped"] == 2 and counts["photos"] == 1
    coins = await _coins(ws)
    good = coins["aaaaaaaaaaaa"]
    assert good["pcgs_value"] == 10 and "pcgs_link" not in good and good["photos"] == ["obverse"]
    points = (await ws("history"))["points"]
    assert any(p["d"] == "2025-01-01" for p in points) and not any(p["d"] == "nope" for p in points)


async def test_backup_needs_admin(hass: HomeAssistant, hass_client, hass_admin_user):
    await _setup(hass)
    hass_admin_user.groups = []
    client = await hass_client()
    assert (await client.get("/api/coin_catalog/backup")).status == 403
    form = aiohttp.FormData()
    form.add_field("file", b"x", filename="b.zip")
    assert (await client.post("/api/coin_catalog/restore", data=form)).status == 403


async def test_totals_worked_out_once_per_save(hass: HomeAssistant, hass_ws_client):
    from unittest.mock import patch

    from custom_components.coin_catalog import catalog as catalog_mod

    await _setup(hass)
    ws = Ws(await hass_ws_client(hass))
    real = catalog_mod.stats
    calls = []

    def counted(*args, **kw):
        calls.append(1)
        return real(*args, **kw)

    with patch.object(catalog_mod, "stats", counted):
        await ws("save_coin", coin={"title": "x", "manual_value": 5})
        await hass.async_block_till_done()
    assert len(calls) == 1
    assert hass.states.get("sensor.coin_collection_collection_value").state == "5.0"
