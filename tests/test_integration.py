from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.coin_catalog.const import DOMAIN

PCGS = "https://api.pcgs.com/publicapi"
NUM = "https://api.numista.com/v3"


async def _setup(hass, data=None, options=None):
    entry = MockConfigEntry(domain=DOMAIN, title="Coin Catalog", data=data or {}, options=options or {})
    entry.add_to_hass(hass)
    assert await async_setup_component(hass, "http", {})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_config_flow(hass: HomeAssistant):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    with patch("custom_components.coin_catalog.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"numista_key": "abc", "pcgs_daily_budget": 50})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"numista_key": "abc", "pcgs_daily_budget": 50, "refresh_hour": 3, "upc_lookup": True}


async def test_options_flow(hass: HomeAssistant):
    entry = await _setup(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"manual_silver_spot": 31.5})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert hass.states.get("sensor.coin_collection_silver_spot_price").state == "31.5"


async def test_panel_sensors_and_crud(hass: HomeAssistant, hass_ws_client):
    entry = await _setup(hass, options={"manual_silver_spot": 30})
    assert "coin-catalog" in hass.data["frontend_panels"]
    ws = await hass_ws_client(hass)

    await ws.send_json({"id": 1, "type": "coin_catalog/schema"})
    msg = await ws.receive_json()
    assert msg["success"] and len(msg["result"]["fields"]) > 50

    coin = {"title": "1921 Morgan dollar", "denomination": "Dollar", "year": "1921", "composition": "Silver",
            "fineness": "0.9", "weight_g": "26.73", "manual_value": "60", "price_paid": "40", "quantity": "2"}
    await ws.send_json({"id": 2, "type": "coin_catalog/save_coin", "coin": coin})
    msg = await ws.receive_json()
    assert msg["success"], msg
    coin_id = msg["result"]["coin_id"]
    await hass.async_block_till_done()

    assert hass.states.get("sensor.coin_collection_collection_value").state == "120.0"
    assert hass.states.get("sensor.coin_collection_coins").state == "2"
    assert hass.states.get("sensor.coin_collection_gain_or_loss").state == "80.0"
    assert float(hass.states.get("sensor.coin_collection_melt_value").state) > 40

    await ws.send_json({"id": 3, "type": "coin_catalog/save_coin", "coin": {"title": ""}})
    msg = await ws.receive_json()
    assert not msg["success"] and msg["error"]["code"] == "invalid"

    await ws.send_json({"id": 4, "type": "coin_catalog/save_set", "name": "Morgans", "target": 4})
    set_id = (await ws.receive_json())["result"]["set_id"]
    await ws.send_json({"id": 5, "type": "coin_catalog/save_coin", "coin_id": coin_id, "coin": {**coin, "set_id": set_id}})
    assert (await ws.receive_json())["success"]

    await ws.send_json({"id": 6, "type": "coin_catalog/list"})
    msg = await ws.receive_json()
    snap = msg["result"]
    assert snap["coins"][0]["value_total"] == 120 and snap["stats"]["sets"][set_id]["percent"] == 25.0

    await ws.send_json({"id": 7, "type": "coin_catalog/export_csv"})
    csv_text = (await ws.receive_json())["result"]["csv"]
    assert "1921 Morgan dollar" in csv_text and "value_total" in csv_text.splitlines()[0]

    await ws.send_json({"id": 8, "type": "coin_catalog/import_csv", "csv": "year,mint_mark,denomination,grade\n1909,S,Cent,12\n,,,\n"})
    assert (await ws.receive_json())["result"]["imported"] == 1

    await ws.send_json({"id": 9, "type": "coin_catalog/delete_coin", "coin_id": coin_id})
    assert (await ws.receive_json())["success"]
    await hass.async_block_till_done()
    assert hass.states.get("sensor.coin_collection_coins").state == "1"

    # Survives a restart of the integration.
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.coin_collection_coins").state == "1"

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert "coin-catalog" not in hass.data["frontend_panels"]


async def test_non_admin_cannot_write(hass: HomeAssistant, hass_ws_client, hass_read_only_access_token):
    await _setup(hass)
    ws = await hass_ws_client(hass, hass_read_only_access_token)
    await ws.send_json({"id": 1, "type": "coin_catalog/save_coin", "coin": {"title": "x"}})
    msg = await ws.receive_json()
    assert not msg["success"] and msg["error"]["code"] == "unauthorized"
    await ws.send_json({"id": 2, "type": "coin_catalog/list"})
    assert (await ws.receive_json())["success"]


async def test_pcgs_refresh_and_budget(hass: HomeAssistant, hass_ws_client, aioclient_mock):
    aioclient_mock.get(f"{PCGS}/coindetail/GetCoinFactsByGrade", json={"IsValidRequest": True, "ServerMessage": "Request successful", "PCGSNo": 7172, "Name": "1921 $1", "PriceGuideValue": 85.0})
    aioclient_mock.get(f"{PCGS}/coindetail/GetCoinFactsByCertNo/12345678", json={"IsValidRequest": True, "ServerMessage": "Request successful", "PCGSNo": 7172, "Name": "1921 $1", "Year": 1921, "Grade": "MS63", "PriceGuideValue": 85.0, "CertNo": "12345678"})
    await _setup(hass, data={"pcgs_token": "tok", "pcgs_daily_budget": 1})
    ws = await hass_ws_client(hass)
    ids = []
    for n, title in enumerate(["a", "b"]):
        await ws.send_json({"id": 10 + n, "type": "coin_catalog/save_coin", "coin": {"title": title, "pcgs_number": "7172", "grade": 63}})
        ids.append((await ws.receive_json())["result"]["coin_id"])

    await ws.send_json({"id": 20, "type": "coin_catalog/pcgs_cert", "cert": "12345678"})
    msg = await ws.receive_json()
    assert msg["success"], msg
    r = msg["result"]
    assert r["grade"] == 63 and r["pcgs_value"] == 85.0 and r["slabbed"] is True and r["grading_service"] == "PCGS"
    assert aioclient_mock.mock_calls[-1][3]["Authorization"] == "bearer tok"

    await ws.send_json({"id": 21, "type": "coin_catalog/refresh_all"})
    msg = await ws.receive_json()
    assert msg["result"]["refreshed"] == 1 and "1 coins wait" in msg["result"]["notes"][0]
    await hass.async_block_till_done()
    assert hass.states.get("sensor.coin_collection_collection_value").state == "85.0"
    assert hass.states.get("sensor.coin_collection_pcgs_lookups_left_today").state == "98"

    # A changed grade clears the old PCGS value.
    await ws.send_json({"id": 22, "type": "coin_catalog/list"})
    coins = {c["id"]: c for c in (await ws.receive_json())["result"]["coins"]}
    done = next(i for i in ids if coins[i].get("pcgs_value"))
    await ws.send_json({"id": 23, "type": "coin_catalog/save_coin", "coin_id": done, "coin": {"title": "a", "pcgs_number": "7172", "grade": 64}})
    await ws.receive_json()
    await ws.send_json({"id": 24, "type": "coin_catalog/list"})
    coins = {c["id"]: c for c in (await ws.receive_json())["result"]["coins"]}
    assert "pcgs_value" not in coins[done]


async def test_pcgs_errors(hass: HomeAssistant, hass_ws_client, aioclient_mock):
    aioclient_mock.get(f"{PCGS}/coindetail/GetCoinFactsByCertNo/999", json={"IsValidRequest": True, "ServerMessage": "No data found"})
    aioclient_mock.get(f"{PCGS}/coindetail/GetCoinFactsByCertNo/500", status=500)
    await _setup(hass, data={"pcgs_token": "tok"})
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "coin_catalog/pcgs_cert", "cert": "999"})
    msg = await ws.receive_json()
    assert msg["error"]["code"] == "lookup_failed" and "No data" in msg["error"]["message"]
    await ws.send_json({"id": 2, "type": "coin_catalog/pcgs_cert", "cert": "500"})
    msg = await ws.receive_json()
    assert "refused" in msg["error"]["message"]


async def test_no_keys_gives_clear_errors(hass: HomeAssistant, hass_ws_client):
    await _setup(hass)
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "coin_catalog/numista_type", "numista_id": "1492"})
    msg = await ws.receive_json()
    assert "Numista API key" in msg["error"]["message"]
    await ws.send_json({"id": 2, "type": "coin_catalog/refresh_all"})
    assert (await ws.receive_json())["result"]["refreshed"] == 0


async def test_numista(hass: HomeAssistant, hass_ws_client, aioclient_mock):
    aioclient_mock.get(f"{NUM}/types/1492", json={"id": 1492, "title": "1 Dollar Morgan", "issuer": {"name": "United States"}, "min_year": 1878, "max_year": 1921,
        "composition": {"text": "Silver (.900)"}, "weight": 26.73, "size": 38.1, "obverse": {"description": "Liberty", "picture": "https://en.numista.com/o.jpg"}, "reverse": {"description": "Eagle"}})
    aioclient_mock.get(f"{NUM}/types/1492/issues", json=[{"id": 55, "year": 1921, "mint_letter": "D", "mintage": 20345000}])
    aioclient_mock.get(f"{NUM}/types/1492/issues/55/prices", json={"currency": "USD", "prices": [{"grade": "vf", "price": 40}, {"grade": "unc", "price": 70}]})
    aioclient_mock.get(f"{NUM}/types", json={"count": 1, "types": [{"id": 1492, "title": "1 Dollar Morgan", "min_year": 1878, "max_year": 1921, "issuer": {"name": "United States"}}]})
    await _setup(hass, data={"numista_key": "k"})
    ws = await hass_ws_client(hass)

    await ws.send_json({"id": 1, "type": "coin_catalog/numista_search", "query": "morgan dollar"})
    msg = await ws.receive_json()
    assert msg["result"]["results"][0]["numista_id"] == "1492"
    assert aioclient_mock.mock_calls[-1][3]["Numista-API-Key"] == "k"

    await ws.send_json({"id": 2, "type": "coin_catalog/numista_type", "numista_id": "N# 1492"})
    d = (await ws.receive_json())["result"]
    assert d["title"] == "1 Dollar Morgan" and d["composition"] == "Silver (.900)" and d["obverse"] == "Liberty"
    assert d["issues"][0]["issue_id"] == 55 and d["source"] == "Numista"

    await ws.send_json({"id": 3, "type": "coin_catalog/numista_prices", "numista_id": "1492", "issue_id": 55})
    p = (await ws.receive_json())["result"]
    assert p["prices"][1] == {"grade": "unc", "price": 70}

    # Nothing from Numista is stored in the catalog.
    catalog = hass.config_entries.async_entries(DOMAIN)[0].runtime_data
    assert "1 Dollar Morgan" not in str(catalog.data)


async def test_spot_and_nightly(hass: HomeAssistant, aioclient_mock, freezer):
    aioclient_mock.get("https://api.metalpriceapi.com/v1/latest", json={"success": True, "base": "USD", "rates": {"USDXAU": 2650.123, "XAG": 1 / 31.0}})
    freezer.move_to("2026-12-12 07:00:00+00:00")
    await _setup(hass, data={"metals_key": "m", "refresh_hour": 3})
    assert hass.states.get("sensor.coin_collection_gold_spot_price").state == "unknown"
    freezer.move_to("2026-12-13 08:17:00+00:00")  # 03:17 New York time
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert hass.states.get("sensor.coin_collection_gold_spot_price").state == "2650.12"
    assert hass.states.get("sensor.coin_collection_silver_spot_price").state == "31.0"
    assert hass.states.get("sensor.coin_collection_last_value_refresh").state != "unknown"


async def test_photo_upload(hass: HomeAssistant, hass_ws_client, hass_client, tmp_path):
    await _setup(hass)
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "coin_catalog/save_coin", "coin": {"title": "x"}})
    coin_id = (await ws.receive_json())["result"]["coin_id"]
    client = await hass_client()
    import aiohttp
    form = aiohttp.FormData()
    form.add_field("file", b"\xff\xd8\xff\xe0fakejpeg", filename="a.jpg", content_type="image/jpeg")
    resp = await client.post(f"/api/coin_catalog/photo/{coin_id}/obverse", data=form)
    assert resp.status == 200
    bad = aiohttp.FormData()
    bad.add_field("file", b"not an image", filename="a.txt")
    assert (await client.post(f"/api/coin_catalog/photo/{coin_id}/obverse", data=bad)).status == 415
    assert (await client.post(f"/api/coin_catalog/photo/{coin_id}/../../x", data=bad)).status == 404
    resp = await client.get(f"/api/coin_catalog/photo/{coin_id}/obverse")
    assert resp.status == 200 and (await resp.read()).startswith(b"\xff\xd8")
    await ws.send_json({"id": 2, "type": "coin_catalog/delete_photo", "coin_id": coin_id, "slot": "obverse"})
    assert (await ws.receive_json())["success"]
    assert (await client.get(f"/api/coin_catalog/photo/{coin_id}/obverse")).status == 404


async def test_panel_script_served(hass: HomeAssistant, hass_client):
    await _setup(hass)
    client = await hass_client()
    resp = await client.get("/coin_catalog_static/coin-catalog-panel.js")
    text = await resp.text()
    assert resp.status == 200 and "coin-catalog-panel" in text and "My Coin Catalog" in text
    logo = await client.get("/coin_catalog_static/logo.webp")
    assert logo.status == 200 and logo.content_type == "image/webp"
    assert (await logo.read())[8:12] == b"WEBP"


def test_brand_images():
    """Brand images for HA 2026.3+ (icon 256 and 512 square, logos 128 and 256 tall)."""
    from pathlib import Path

    from PIL import Image

    brand = Path(__file__).parent.parent / "custom_components" / "coin_catalog" / "brand"
    sizes = {name: Image.open(brand / name).size for name in (
        "icon.png", "icon@2x.png", "logo.png", "logo@2x.png", "dark_logo.png", "dark_logo@2x.png")}
    assert sizes["icon.png"] == (256, 256) and sizes["icon@2x.png"] == (512, 512)
    assert sizes["logo.png"][1] == 128 and sizes["logo@2x.png"][1] == 256
    assert Image.open(brand / "icon.png").mode == "RGBA"


async def test_mint_sets(hass: HomeAssistant, hass_ws_client):
    await _setup(hass)
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "coin_catalog/add_mint_sets", "item_type": "Uncirculated Mint Set", "from_year": 2020, "to_year": 2024, "price_paid": 25})
    msg = await ws.receive_json()
    assert msg["success"], msg
    assert msg["result"]["added"] == 5
    # Running it again over overlapping years only adds the new ones.
    await ws.send_json({"id": 2, "type": "coin_catalog/add_mint_sets", "item_type": "Uncirculated Mint Set", "from_year": 2026, "to_year": 2023})
    assert (await ws.receive_json())["result"]["added"] == 2
    await ws.send_json({"id": 3, "type": "coin_catalog/add_mint_sets", "item_type": "Coin", "from_year": 2020, "to_year": 2021})
    assert (await ws.receive_json())["error"]["code"] == "invalid"
    await hass.async_block_till_done()
    assert hass.states.get("sensor.coin_collection_mint_sets").state == "7"
    assert hass.states.get("sensor.coin_collection_coins").state == "0"
    assert hass.states.get("sensor.coin_collection_collection_cost").state == "125.0"

    await ws.send_json({"id": 4, "type": "coin_catalog/list"})
    sets = (await ws.receive_json())["result"]["coins"]
    s2026 = next(c for c in sets if c["year"] == 2026)
    assert s2026["title"] == "2026 Uncirculated Mint Set" and s2026["purchase_place"] == "United States Mint"

    await ws.send_json({"id": 5, "type": "coin_catalog/save_coin", "coin_id": s2026["id"], "coin": {**s2026, "contents": "2026 P Lincoln cent\n2026 D Lincoln cent", "pieces_in_set": 2, "price_paid": 30, "storage_location": "Safe"}})
    assert (await ws.receive_json())["success"]
    await ws.send_json({"id": 6, "type": "coin_catalog/copy_next_year", "coin_id": s2026["id"]})
    new_id = (await ws.receive_json())["result"]["coin_id"]
    await ws.send_json({"id": 7, "type": "coin_catalog/list"})
    new = next(c for c in (await ws.receive_json())["result"]["coins"] if c["id"] == new_id)
    assert new["year"] == 2027 and new["title"] == "2027 Uncirculated Mint Set"
    assert new["storage_location"] == "Safe" and new["pieces_in_set"] == 2 and new["original_packaging"] is True
    assert "price_paid" not in new and "contents" not in new


async def test_copy_next_year_for_coin(hass: HomeAssistant, hass_ws_client):
    await _setup(hass)
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "coin_catalog/save_coin", "coin": {"title": "2025 Silver Eagle", "year": 2025, "denomination": "Silver eagle"}})
    cid = (await ws.receive_json())["result"]["coin_id"]
    await ws.send_json({"id": 2, "type": "coin_catalog/copy_next_year", "coin_id": cid})
    new_id = (await ws.receive_json())["result"]["coin_id"]
    await ws.send_json({"id": 3, "type": "coin_catalog/list"})
    new = next(c for c in (await ws.receive_json())["result"]["coins"] if c["id"] == new_id)
    assert new["title"] == "2026 Silver Eagle" and new["item_type"] == "Coin"


def _numista_mocks(aioclient_mock):
    aioclient_mock.get(f"{NUM}/types/1492", json={"id": 1492, "title": "1 Dollar Morgan", "obverse": {"picture": "https://en.numista.com/o.jpg",
        "picture_copyright": "Heritage Auctions", "picture_copyright_url": "https://ha.com", "picture_license_name": "CC BY-NC-SA"}})
    aioclient_mock.get(f"{NUM}/types/1492/issues", json=[])
    aioclient_mock.get(f"{NUM}/types", json={"count": 1, "types": [{"id": 1492, "title": "1 Dollar Morgan"}]})


async def test_numista_terms_detail_limit(hass: HomeAssistant, hass_ws_client, aioclient_mock, freezer):
    """Numista's terms: at most 15 detail lookups per successful search."""
    _numista_mocks(aioclient_mock)
    await _setup(hass, data={"numista_key": "k"})
    ws = await hass_ws_client(hass)  # sign in before moving the clock
    freezer.move_to("2026-12-10 15:00:00+00:00")
    n = 0

    async def call(kind, **kw):
        nonlocal n
        n += 1
        await ws.send_json({"id": n, "type": f"coin_catalog/{kind}", **kw})
        return await ws.receive_json()

    # Details before any search: refused, and Numista is not called.
    msg = await call("numista_type", numista_id="1492")
    assert "for each search" in msg["error"]["message"] and aioclient_mock.call_count == 0

    assert (await call("numista_search", query="morgan"))["success"]
    for _ in range(15):
        d = await call("numista_type", numista_id="1492")
        assert d["success"]
    assert d["result"]["picture_credits"][0]["copyright"] == "Heritage Auctions"
    assert "for each search" in (await call("numista_type", numista_id="1492"))["error"]["message"]

    # 1 search + 15 x (detail + issues) = 31 requests counted.
    catalog = hass.config_entries.async_entries(DOMAIN)[0].runtime_data
    assert catalog.numista_requests_left() == 2000 - 31
    await hass.async_block_till_done()
    assert hass.states.get("sensor.coin_collection_numista_requests_left_this_month").state == str(2000 - 31)
    assert "1 Dollar Morgan" not in str(catalog.data) and "Heritage" not in str(catalog.data)

    # Two days later, same month: the month total would allow more, but no
    # search since the start of yesterday, so details wait for a new search.
    freezer.move_to("2026-12-12 15:00:00+00:00")
    assert (await call("numista_search", query="morgan"))["success"]
    assert (await call("numista_type", numista_id="1492"))["success"]
    freezer.move_to("2026-12-14 01:00:00+00:00")
    assert "for each search" in (await call("numista_type", numista_id="1492"))["error"]["message"]

    # New month: counts start again.
    freezer.move_to("2027-01-01 00:30:00+00:00")
    assert catalog.numista_requests_left() == 2000
    assert "for each search" in (await call("numista_type", numista_id="1492"))["error"]["message"]


async def test_numista_terms_monthly_cap(hass: HomeAssistant, hass_ws_client, aioclient_mock):
    _numista_mocks(aioclient_mock)
    await _setup(hass, data={"numista_key": "k"})
    catalog = hass.config_entries.async_entries(DOMAIN)[0].runtime_data
    usage = catalog._numista_usage()
    usage["requests"] = 1999
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "coin_catalog/numista_search", "query": "morgan"})
    assert (await ws.receive_json())["success"]
    await ws.send_json({"id": 2, "type": "coin_catalog/numista_search", "query": "morgan"})
    msg = await ws.receive_json()
    assert "used up" in msg["error"]["message"] and aioclient_mock.call_count == 1


async def test_numista_errors_not_counted_as_successes(hass: HomeAssistant, hass_ws_client, aioclient_mock):
    aioclient_mock.get(f"{NUM}/types", status=500)
    await _setup(hass, data={"numista_key": "k"})
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "coin_catalog/numista_search", "query": "morgan"})
    assert not (await ws.receive_json())["success"]
    catalog = hass.config_entries.async_entries(DOMAIN)[0].runtime_data
    assert catalog.numista_details_left() == 0 and catalog.numista_requests_left() == 1999


def _jpeg(size=(800, 600)) -> bytes:
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", size, (200, 170, 60)).save(buf, "JPEG")
    return buf.getvalue()


async def test_value_history(hass: HomeAssistant, hass_ws_client, freezer):
    await _setup(hass)
    ws = await hass_ws_client(hass)  # sign in before the clock moves
    freezer.move_to("2026-12-01 15:00:00")
    await ws.send_json({"id": 1, "type": "coin_catalog/save_coin", "coin": {"title": "a", "manual_value": "50", "price_paid": "30"}})
    coin_id = (await ws.receive_json())["result"]["coin_id"]
    await ws.send_json({"id": 2, "type": "coin_catalog/save_coin", "coin_id": coin_id, "coin": {"title": "a", "manual_value": "70", "price_paid": "30"}})
    assert (await ws.receive_json())["success"]
    freezer.move_to("2026-12-05 15:00:00")
    await ws.send_json({"id": 3, "type": "coin_catalog/save_coin", "coin": {"title": "b", "manual_value": "10"}})
    assert (await ws.receive_json())["success"]

    await ws.send_json({"id": 4, "type": "coin_catalog/history"})
    points = (await ws.receive_json())["result"]["points"]
    assert [p["d"] for p in points] == ["2026-12-01", "2026-12-05"]
    assert points[0]["v"] == 70 and points[0]["c"] == 30 and points[1]["v"] == 80 and points[1]["n"] == 2

    await ws.send_json({"id": 5, "type": "coin_catalog/history", "days": 2})
    assert [p["d"] for p in (await ws.receive_json())["result"]["points"]] == ["2026-12-05"]


async def test_problems_and_grade_label(hass: HomeAssistant, hass_ws_client):
    from custom_components.coin_catalog.models import grade_label

    await _setup(hass)
    ws = await hass_ws_client(hass)
    coin = {"title": "1909-S VDB cent", "problems": ["Cleaned", "not a real problem"], "details_grade": True,
            "grade": "40", "toning": "Album toning"}
    await ws.send_json({"id": 1, "type": "coin_catalog/save_coin", "coin": coin})
    assert (await ws.receive_json())["success"]
    await ws.send_json({"id": 2, "type": "coin_catalog/list"})
    saved = (await ws.receive_json())["result"]["coins"][0]
    assert saved["problems"] == ["Cleaned"] and saved["details_grade"] is True
    assert grade_label(saved).endswith("Details") and "40" in grade_label(saved)

    await ws.send_json({"id": 3, "type": "coin_catalog/export_csv", "kind": "all"})
    csv_text = (await ws.receive_json())["result"]["csv"]
    assert "Cleaned" in csv_text


async def test_grading_submission(hass: HomeAssistant, hass_ws_client):
    await _setup(hass)
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "coin_catalog/save_coin", "coin": {"title": "1881-S Morgan", "grade": "63", "price_paid": "80"}})
    coin_id = (await ws.receive_json())["result"]["coin_id"]

    sub = {"service": "PCGS", "status": "sent", "number": "12345678", "date_sent": "2026-12-01",
           "items": [{"coin_id": coin_id, "request": "Grading", "fee": "25", "declared_value": "150"},
                     {"coin_id": "nope"}]}
    await ws.send_json({"id": 2, "type": "coin_catalog/save_submission", "submission": sub})
    msg = await ws.receive_json()
    assert msg["success"], msg
    sub_id = msg["result"]["submission_id"]
    await hass.async_block_till_done()
    assert hass.states.get("sensor.coin_collection_coins_away_for_grading").state == "1"

    sub["status"] = "returned"
    sub["items"][0].update({"result_grade": "65", "result_designation": "DMPL", "result_cert": "87654321"})
    await ws.send_json({"id": 3, "type": "coin_catalog/save_submission", "submission_id": sub_id, "submission": sub})
    assert (await ws.receive_json())["success"]
    await ws.send_json({"id": 4, "type": "coin_catalog/apply_submission", "submission_id": sub_id})
    assert (await ws.receive_json())["result"]["updated"] == 1
    await ws.send_json({"id": 5, "type": "coin_catalog/apply_submission", "submission_id": sub_id})
    assert (await ws.receive_json())["result"]["updated"] == 0  # only once

    await ws.send_json({"id": 6, "type": "coin_catalog/list"})
    snap = (await ws.receive_json())["result"]
    coin = snap["coins"][0]
    assert coin["grade"] == 65 and coin["cert_number"] == "87654321" and coin["designation"] == "DMPL"
    assert coin["slabbed"] is True and coin["grading_service"] == "PCGS"
    assert len(snap["submissions"]) == 1 and len(snap["submissions"][0]["items"]) == 1
    assert snap["stats"]["grading_open"] == 0
    await hass.async_block_till_done()
    assert hass.states.get("sensor.coin_collection_coins_away_for_grading").state == "0"

    await ws.send_json({"id": 7, "type": "coin_catalog/delete_coin", "coin_id": coin_id})
    assert (await ws.receive_json())["success"]
    await ws.send_json({"id": 8, "type": "coin_catalog/list"})
    assert (await ws.receive_json())["result"]["submissions"][0]["items"] == []
    await ws.send_json({"id": 9, "type": "coin_catalog/delete_submission", "submission_id": sub_id})
    assert (await ws.receive_json())["success"]


async def test_grading_needs_admin(hass: HomeAssistant, hass_ws_client, hass_read_only_access_token):
    await _setup(hass)
    ws = await hass_ws_client(hass, hass_read_only_access_token)
    await ws.send_json({"id": 1, "type": "coin_catalog/save_submission", "submission": {"service": "PCGS"}})
    msg = await ws.receive_json()
    assert not msg["success"] and msg["error"]["code"] == "unauthorized"


async def test_thumbnails_and_report(hass: HomeAssistant, hass_ws_client, hass_client, hass_client_no_auth):
    await _setup(hass)
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "coin_catalog/save_coin", "coin": {
        "title": "2024 Uncirculated Mint Set", "item_type": "Uncirculated Mint Set", "year": "2024",
        "manual_value": "30", "price_paid": "25", "storage_location": "Safe deposit box 12"}})
    set_id = (await ws.receive_json())["result"]["coin_id"]
    await ws.send_json({"id": 2, "type": "coin_catalog/save_coin", "coin": {
        "title": "1921 Morgan <b>dollar</b>", "year": "1921", "grade": "64", "manual_value": "90"}})
    coin_id = (await ws.receive_json())["result"]["coin_id"]

    client = await hass_client()
    import io

    import aiohttp
    from PIL import Image

    form = aiohttp.FormData()
    form.add_field("file", _jpeg(), filename="a.jpg", content_type="image/jpeg")
    assert (await client.post(f"/api/coin_catalog/photo/{coin_id}/obverse", data=form)).status == 200
    resp = await client.get(f"/api/coin_catalog/photo/{coin_id}/obverse?w=200")
    assert resp.status == 200
    assert max(Image.open(io.BytesIO(await resp.read())).size) == 200
    assert (await client.get(f"/api/coin_catalog/photo/{coin_id}/obverse?w=9999")).status in (200, 400)

    resp = await client.get("/api/coin_catalog/report?group=year&photos=1")
    assert resp.status == 200 and resp.content_type == "text/html"
    html = await resp.text()
    assert "My Coin Catalog" in html and "1921" in html and "2024" in html
    assert "<b>dollar</b>" not in html and "&lt;b&gt;dollar" in html  # escaped
    assert "Safe deposit box" not in html  # storage places off by default
    assert "authSig=" in html  # photos are signed for the printed page

    html = await (await client.get("/api/coin_catalog/report?group=location&location=1&for=Acme%20Insurance")).text()
    assert "Safe deposit box 12" in html and "Acme Insurance" in html

    anon = await hass_client_no_auth()
    assert (await anon.get("/api/coin_catalog/report")).status == 401
    await ws.send_json({"id": 3, "type": "auth/sign_path", "path": "/api/coin_catalog/report?group=type&photos=0"})
    signed = (await ws.receive_json())["result"]["path"]
    resp = await anon.get(signed)
    assert resp.status == 200 and "Uncirculated Mint Set" in await resp.text()
    assert set_id


def test_scan_reader_parses_labels():
    """The label reader's text parsing (no barcode decoding here)."""
    import json
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    if not node:
        return
    scan = Path(__file__).parent.parent / "custom_components" / "coin_catalog" / "frontend" / "scan.js"
    script = (
        f"import {{ certFromText }} from {json.dumps(scan.as_uri())};"
        "const cases = ['https://www.pcgs.com/cert/45678901', 'https://www.ngccoin.com/certlookup/6543210-001/',"
        "'000123456500045678901', '45678901', 'hello'];"
        "console.log(JSON.stringify(cases.map(certFromText)));"
    )
    out = subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, check=True).stdout
    r = json.loads(out)
    assert r[0]["cert"] == "45678901" and r[0]["service"] == "PCGS" and not r[0]["guessed"]
    assert r[1]["cert"] == "6543210-001" and r[1]["service"] == "NGC"
    assert r[2]["cert"] == "45678901" and r[2]["guessed"]
    assert r[3]["cert"] == "45678901" and r[4]["cert"] is None


async def _pcgs_valued_coin(hass, hass_ws_client, aioclient_mock):
    aioclient_mock.get(f"{PCGS}/coindetail/GetCoinFactsByGrade", json={"IsValidRequest": True, "ServerMessage": "Request successful", "PCGSNo": 7172, "PriceGuideValue": 85.0})
    await _setup(hass, data={"pcgs_token": "tok", "pcgs_daily_budget": 10})
    ws = await hass_ws_client(hass)
    coin = {"title": "1921 Morgan", "year": "1921", "pcgs_number": "7172", "grade": 63, "price_paid": "40",
            "mintage": "44690000", "edge": "Reeded", "pcgs_fields": ["mintage", "edge", "title"]}
    await ws.send_json({"id": 1, "type": "coin_catalog/save_coin", "coin": coin})
    coin_id = (await ws.receive_json())["result"]["coin_id"]
    await ws.send_json({"id": 2, "type": "coin_catalog/refresh_coin", "coin_id": coin_id})
    assert (await ws.receive_json())["success"]
    await hass.async_block_till_done()
    return ws, coin_id


async def test_pcgs_credit_and_report_option(hass: HomeAssistant, hass_ws_client, hass_client, aioclient_mock):
    ws, _ = await _pcgs_valued_coin(hass, hass_ws_client, aioclient_mock)
    state = hass.states.get("sensor.coin_collection_collection_value")
    assert state.state == "85.0" and "Collectors Universe" in state.attributes["attribution"]

    await ws.send_json({"id": 3, "type": "coin_catalog/schema"})
    schema = (await ws.receive_json())["result"]
    assert schema["pcgs_link"] == "https://www.pcgs.com" and schema["pcgs_credit"].startswith("the Data is obtained")

    client = await hass_client()
    html = await (await client.get("/api/coin_catalog/report")).text()
    assert "$85.00" not in html and "PCGS price guide values are left out" in html
    assert "Collectors Universe" not in html

    html = await (await client.get("/api/coin_catalog/report?pcgs=1")).text()
    assert "$85.00" in html and 'href="https://www.pcgs.com"' in html
    assert "the Data is obtained from and is subject to a license agreement with Collectors Universe, Inc. and its divisions PCGS and PSA." in html
    assert "position:fixed" in html  # credit repeats on every printed page


async def test_remove_pcgs_data(hass: HomeAssistant, hass_ws_client, aioclient_mock):
    ws, _coin_id = await _pcgs_valued_coin(hass, hass_ws_client, aioclient_mock)
    await ws.send_json({"id": 3, "type": "coin_catalog/list"})
    coin = (await ws.receive_json())["result"]["coins"][0]
    assert coin["pcgs_fields"] == ["mintage", "edge"]  # title is the owner's, not a PCGS detail

    await ws.send_json({"id": 4, "type": "coin_catalog/history"})
    point = (await ws.receive_json())["result"]["points"][-1]
    assert point["v"] == 85.0 and point["p"] == 85.0

    await ws.send_json({"id": 5, "type": "coin_catalog/remove_pcgs_data"})
    msg = await ws.receive_json()
    assert msg["success"] and msg["result"]["coins"] == 1 and msg["result"]["details"] == 2

    await ws.send_json({"id": 6, "type": "coin_catalog/list"})
    coin = (await ws.receive_json())["result"]["coins"][0]
    for key in ("pcgs_value", "pcgs_value_date", "pcgs_fields", "mintage", "edge"):
        assert key not in coin
    assert coin["pcgs_number"] == "7172" and coin["grade"] == 63 and coin["year"] == 1921

    await ws.send_json({"id": 7, "type": "coin_catalog/history"})
    points = (await ws.receive_json())["result"]["points"]
    assert all(p["p"] == 0 for p in points) and points[-1]["v"] == 0
    await hass.async_block_till_done()
    assert hass.states.get("sensor.coin_collection_collection_value").attributes.get("attribution") is None


async def test_remove_pcgs_drops_old_history_points(hass: HomeAssistant, hass_ws_client):
    entry = await _setup(hass)
    catalog = entry.runtime_data
    catalog.data["meta"]["history"] = [{"d": "2026-12-01", "v": 50, "c": 10, "m": 0, "n": 1}]
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "coin_catalog/remove_pcgs_data"})
    assert (await ws.receive_json())["result"]["history_points_removed"] == 1


async def test_pcgs_barcode_lookup(hass: HomeAssistant, hass_ws_client, aioclient_mock):
    aioclient_mock.get(f"{PCGS}/coindetail/GetCoinFactsByBarcode", json={"IsValidRequest": True, "ServerMessage": "Request successful", "PCGSNo": 7172, "Grade": "MS64", "CertNo": "45678901", "PriceGuideValue": 120})
    await _setup(hass, data={"pcgs_token": "tok"})
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "coin_catalog/pcgs_barcode", "barcode": "000717264045678901", "cert": "45678901"})
    msg = await ws.receive_json()
    assert msg["success"], msg
    r = msg["result"]
    assert r["looked_up_by"] == "barcode" and r["cert_number"] == "45678901" and r["grade"] == 64
    assert r["barcode"] == "000717264045678901" and r["grading_service"] == "PCGS"
    call = aioclient_mock.mock_calls[-1]
    assert call[1].query["barcode"] == "000717264045678901"
    assert call[1].query["gradingService"] == "PCGS"


async def test_pcgs_barcode_lookup_ngc(hass: HomeAssistant, hass_ws_client, aioclient_mock):
    ngc = "https://www.ngccoin.com/certlookup/6543210-001/"
    aioclient_mock.get(f"{PCGS}/coindetail/GetCoinFactsByBarcode", json={
        "IsValidRequest": True, "ServerMessage": "Request successful", "PCGSNo": "9800", "Name": "1921 Morgan Dollar",
        "Grade": "MS63", "CertNo": "", "PriceGuideValue": 85})
    await _setup(hass, data={"pcgs_token": "tok"})
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "coin_catalog/pcgs_barcode", "barcode": ngc, "service": "NGC"})
    msg = await ws.receive_json()
    assert msg["success"], msg
    r = msg["result"]
    assert r["grading_service"] == "NGC" and r["barcode"] == ngc and r["pcgs_number"] == "9800" and r["grade"] == 63
    assert "cert_number" not in r  # the NGC cert read from the label stays
    assert aioclient_mock.mock_calls[-1][1].query["gradingService"] == "NGC"


async def test_pcgs_barcode_ngc_has_no_cert_fallback(hass: HomeAssistant, hass_ws_client, aioclient_mock):
    aioclient_mock.get(f"{PCGS}/coindetail/GetCoinFactsByBarcode", status=404)
    await _setup(hass, data={"pcgs_token": "tok"})
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "coin_catalog/pcgs_barcode", "barcode": "6543210-001", "cert": "6543210-001", "service": "NGC"})
    assert not (await ws.receive_json())["success"]
    assert aioclient_mock.call_count == 1  # no PCGS cert lookup for an NGC cert
    await ws.send_json({"id": 2, "type": "coin_catalog/pcgs_barcode", "barcode": "6543210-001", "service": "ANACS"})
    assert not (await ws.receive_json())["success"]


def test_coinfacts_fields_from_documented_answer():
    from custom_components.coin_catalog.api import PcgsClient

    answer = {
        "PCGSNo": "7172", "CertNo": "45678901", "Name": "1881-S $1", "Year": 1881, "Denomination": "$1",
        "Mintage": "12,760,000", "MintMark": "S", "MintLocation": "San Francisco", "MetalContent": "90% Silver, 10% Copper",
        "Diameter": 38.1, "Edge": "Reeded", "Weight": 26.73, "Country": "United States", "Grade": "MS64",
        "Designation": "", "PriceGuideValue": 120, "Population": 0, "PopHigher": 0,
        "CoinFactsLink": "https://www.pcgs.com/coinfacts/coin/1881-s-1/7172", "Designer": "George T. Morgan",
        "MajorVariety": "VAM-27", "MinorVariety": "", "DieVariety": "Top 100", "SeriesName": "Morgan Dollar",
        "Category": "Dollars", "IsValidRequest": True, "ServerMessage": "Request successful",
    }
    r = PcgsClient._to_fields(answer)
    assert r["variety"] == "VAM-27, Top 100"
    assert r["composition"] == "Silver" and r["fineness"] == 0.9
    assert r["weight_g"] == 26.73 and r["diameter_mm"] == 38.1 and r["country"] == "United States"
    assert r["pcgs_link"] == "https://www.pcgs.com/coinfacts/coin/1881-s-1/7172"
    assert r["series"] == "Morgan Dollar" and r["obverse_designer"] == "George T. Morgan" and r["pcgs_value"] == 120
    assert r["grade"] == 64 and "designation" not in r
    assert "San Francisco" not in r.values() and "Dollars" not in r.values()
    only_one = PcgsClient._to_fields({"MajorVariety": "", "MinorVariety": "Doubled Die Obverse", "DieVariety": None})
    assert only_one == {"variety": "Doubled Die Obverse"}
    assert "pcgs_link" not in PcgsClient._to_fields({"CoinFactsLink": "javascript:alert(1)"})
    assert "pcgs_link" not in PcgsClient._to_fields({"CoinFactsLink": "https://pcgs.com.example.net/x"})


async def test_lookup_saved_with_coin_and_removed(hass: HomeAssistant, hass_ws_client):
    await _setup(hass)
    ws = await hass_ws_client(hass)
    coin = {"title": "1881-S Morgan", "pcgs_number": "7172", "grade": 64, "composition": "Silver", "fineness": 0.9,
            "weight_g": 26.73, "variety": "VAM-27", "pcgs_fields": ["composition", "fineness", "weight_g", "variety"],
            "pcgs": {"pcgs_value": 120, "pcgs_value_date": "2026-12-13", "pcgs_link": "https://www.pcgs.com/coinfacts/coin/x/7172"}}
    await ws.send_json({"id": 1, "type": "coin_catalog/save_coin", "coin": coin})
    coin_id = (await ws.receive_json())["result"]["coin_id"]
    await ws.send_json({"id": 2, "type": "coin_catalog/list"})
    saved = next(c for c in (await ws.receive_json())["result"]["coins"] if c["id"] == coin_id)
    assert saved["pcgs_value"] == 120 and saved["pcgs_link"].endswith("/7172") and saved["value_from"] == "pcgs"
    assert set(saved["pcgs_fields"]) == {"composition", "fineness", "weight_g", "variety"}

    bad = {"title": "Bad link", "pcgs": {"pcgs_link": "https://evil.example/pcgs.com/"}, "pcgs_link": "javascript:x"}
    await ws.send_json({"id": 3, "type": "coin_catalog/save_coin", "coin": bad})
    bad_id = (await ws.receive_json())["result"]["coin_id"]

    await ws.send_json({"id": 4, "type": "coin_catalog/remove_pcgs_data"})
    assert (await ws.receive_json())["result"]["details"] == 4
    await ws.send_json({"id": 5, "type": "coin_catalog/list"})
    coins = {c["id"]: c for c in (await ws.receive_json())["result"]["coins"]}
    left = coins[coin_id]
    for key in ("pcgs_value", "pcgs_link", "composition", "fineness", "weight_g", "variety"):
        assert key not in left
    assert left["pcgs_number"] == "7172" and left["grade"] == 64
    assert "pcgs_link" not in coins[bad_id]


async def test_pcgs_barcode_falls_back_to_cert(hass: HomeAssistant, hass_ws_client, aioclient_mock):
    aioclient_mock.get(f"{PCGS}/coindetail/GetCoinFactsByBarcode", status=404)
    aioclient_mock.get(f"{PCGS}/coindetail/GetCoinFactsByCertNo/45678901", json={"IsValidRequest": True, "ServerMessage": "Request successful", "PCGSNo": 7172, "Grade": "MS64", "CertNo": "45678901"})
    await _setup(hass, data={"pcgs_token": "tok"})
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "coin_catalog/pcgs_barcode", "barcode": "000717264045678901", "cert": "45678901"})
    r = (await ws.receive_json())["result"]
    assert r["looked_up_by"] == "cert" and r["cert_number"] == "45678901"
    await ws.send_json({"id": 2, "type": "coin_catalog/list"})
    assert (await ws.receive_json())["result"]["stats"]["pcgs_calls_left"] == 98  # both tries counted

    await ws.send_json({"id": 3, "type": "coin_catalog/pcgs_barcode", "barcode": "000717264045678901"})
    msg = await ws.receive_json()
    assert not msg["success"]


async def test_pcgs_admin_only(hass: HomeAssistant, hass_ws_client, hass_read_only_access_token):
    await _setup(hass, data={"pcgs_token": "tok"})
    ws = await hass_ws_client(hass, hass_read_only_access_token)
    for n, cmd in enumerate(("remove_pcgs_data", "pcgs_barcode")):
        extra = {"barcode": "000717264045678901"} if cmd == "pcgs_barcode" else {}
        await ws.send_json({"id": n + 1, "type": f"coin_catalog/{cmd}", **extra})
        msg = await ws.receive_json()
        assert not msg["success"] and msg["error"]["code"] == "unauthorized"


def test_install_docs():
    from pathlib import Path

    root = Path(__file__).parent.parent
    install = (root / "INSTALL.md").read_text()
    readme = (root / "README.md").read_text()
    assert "Marketplace (formerly HACS)" in install and "100.64.0.0/10" in install
    assert "(INSTALL.md)" in readme and "## Personal use" in readme and "## Personal use" in install
    assert "MIT License" in readme


def test_licence_checks_and_release_files():
    import json
    from pathlib import Path

    import yaml

    root = Path(__file__).parent.parent
    assert "MIT License" in (root / "LICENSE").read_text() and "MSakal767" in (root / "LICENSE").read_text()
    manifest = json.loads((root / "custom_components/coin_catalog/manifest.json").read_text())
    assert manifest["codeowners"] == ["@MSakal767"]
    assert manifest["issue_tracker"].startswith("https://github.com/MSakal767/ha-coin-catalog")
    hacs = yaml.safe_load((root / ".github/workflows/validate.yaml").read_text())
    assert hacs["jobs"]["validate-hacs"]["steps"][0]["with"]["category"] == "integration"
    hassfest = yaml.safe_load((root / ".github/workflows/hassfest.yaml").read_text())
    assert any("hassfest" in s.get("uses", "") for s in hassfest["jobs"]["validate"]["steps"])
    assert f"v{manifest['version']}" in (root / "README.md").read_text()
    assert "git tag" in (root / "RELEASING.md").read_text()


def test_ngc_check_button():
    """The coin window's "Check on NGC" button (run in node with a stand-in page)."""
    import json
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    if not node:
        return
    panel = Path(__file__).parent.parent / "custom_components" / "coin_catalog" / "frontend" / "coin-catalog-panel.js"
    script = (
        "let Cls, opened = [];"
        "globalThis.HTMLElement = class { attachShadow() { this.shadowRoot = { querySelector: () => null, querySelectorAll: () => [] }; return this.shadowRoot; } };"
        "globalThis.customElements = { define(_n, c) { Cls = c; }, get() {} };"
        "globalThis.window = globalThis; globalThis.open = (u) => opened.push(u);"
        f"await import({json.dumps(panel.as_uri())});"
        "const p = new Cls(); p._schema = { grades: [{ value: 65, label: 'MS-65' }] }; p._editing = { coin: {} };"
        "const qr = 'http://www.ngccoin.com/certlookup/6543210-001/65/';"
        "const lines = [p._ngcLine({ grading_service: 'PCGS', cert_number: '1' }), p._ngcLine({ grading_service: 'NGC', cert_number: '6543210-001', grade: 65 })];"
        "for (const barcode of [qr, 'https://evil.example/ngccoin.com/certlookup/x', '']) {"
        "  p._readForm = () => ({ grading_service: 'NGC', cert_number: '6543210-001', barcode }); p._openNgc(); }"
        "console.log(JSON.stringify({ lines, opened }));"
    )
    out = json.loads(subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert out["lines"][0] == ""
    assert "ngc-check" in out["lines"][1] and "Verify on NGC" in out["lines"][1] and "page for cert 6543210-001" in out["lines"][1]
    assert out["opened"] == [
        "https://www.ngccoin.com/certlookup/6543210-001/65/",
        "https://www.ngccoin.com/certlookup/",
        "https://www.ngccoin.com/certlookup/",
    ]


async def test_metals_credit(hass: HomeAssistant, hass_ws_client, hass_client, aioclient_mock):
    """MetalpriceAPI's free plan asks for its credit wherever its prices show."""
    aioclient_mock.get("https://api.metalpriceapi.com/v1/latest", json={"success": True, "base": "USD", "rates": {"USDXAU": 2650.0, "USDXAG": 31.0, "USDXPT": 950.0}})
    entry = await _setup(hass, data={"metals_key": "m"})
    catalog = entry.runtime_data
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "coin_catalog/save_coin", "coin": {"title": "Morgan dollar", "composition": "Silver", "weight_g": 26.73, "fineness": 0.9}})
    assert (await ws.receive_json())["success"]

    # No prices yet: no credit anywhere.
    await ws.send_json({"id": 2, "type": "coin_catalog/list"})
    assert (await ws.receive_json())["result"]["stats"]["spot_from_feed"] is False
    assert hass.states.get("sensor.coin_collection_melt_value").attributes.get("attribution") is None
    client = await hass_client()
    assert "MetalpriceAPI" not in await (await client.get("/api/coin_catalog/report")).text()

    await catalog.refresh_spot()
    await hass.async_block_till_done()
    await ws.send_json({"id": 3, "type": "coin_catalog/schema"})
    schema = (await ws.receive_json())["result"]
    assert schema["metals_link"] == "https://metalpriceapi.com/" and schema["metals_name"] == "MetalpriceAPI.com"
    assert schema["metals_link_title"] == "Free Precious Metal Rates API"
    await ws.send_json({"id": 4, "type": "coin_catalog/list"})
    result = (await ws.receive_json())["result"]
    assert result["stats"]["spot_from_feed"] is True and result["coins"][0]["melt_total"] > 0
    for sensor in ("melt_value", "silver_spot_price", "collection_value"):
        assert "Powered by MetalpriceAPI.com" in hass.states.get(f"sensor.coin_collection_{sensor}").attributes["attribution"]
    html = await (await client.get("/api/coin_catalog/report")).text()
    assert 'Powered by <a href="https://metalpriceapi.com/" title="Free Precious Metal Rates API">MetalpriceAPI.com</a>' in html
    assert 'class="has-credits"' in html and "metalpriceapi.com/" in html and "<img" not in html.split('class="credits"')[1]

    # Every price typed in by hand: MetalpriceAPI's data no longer shows.
    hass.config_entries.async_update_entry(entry, options={"manual_gold_spot": 2600, "manual_silver_spot": 30, "manual_platinum_spot": 900})
    await hass.async_block_till_done()
    catalog = entry.runtime_data
    assert catalog.stats()["spot_from_feed"] is False
    assert "MetalpriceAPI" not in await (await client.get("/api/coin_catalog/report")).text()


def test_metals_credit_in_panel():
    """The Spot card and the coin window show the credit (run in node with a stand-in page)."""
    import json
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    if not node:
        return
    panel = Path(__file__).parent.parent / "custom_components" / "coin_catalog" / "frontend" / "coin-catalog-panel.js"
    script = (
        "let Cls;"
        "globalThis.HTMLElement = class { attachShadow() { this.shadowRoot = { querySelector: () => null, querySelectorAll: () => [] }; return this.shadowRoot; } };"
        "globalThis.customElements = { define(_n, c) { Cls = c; }, get() {} };"
        "globalThis.window = globalThis;"
        f"await import({json.dumps(panel.as_uri())});"
        "const p = new Cls(); p._schema = { metals_link: 'https://metalpriceapi.com/', metals_link_title: 'Free Precious Metal Rates API', metals_name: 'MetalpriceAPI.com' };"
        "const stats = { total_value: 1, total_cost: 0, gain: 1, melt_value: 25, coin_count: 1, wanted_count: 0, gold_spot: 2650, silver_spot: 31, pcgs_calls_left: null };"
        "p._data = { stats: { ...stats, spot_from_feed: true } }; const on = p._summary(p._data.stats);"
        "p._data = { stats: { ...stats, spot_from_feed: false } }; const off = p._summary(p._data.stats);"
        "console.log(JSON.stringify({ on, off }));"
    )
    out = json.loads(subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert 'Powered by <a href="https://metalpriceapi.com/" title="Free Precious Metal Rates API"' in out["on"]
    assert "Gold $2,650.00<br>Silver $31.00<br>Platinum" in out["on"]
    assert "MetalpriceAPI" not in out["off"]


async def test_photo_upload_not_admin(hass: HomeAssistant, hass_ws_client, hass_client, hass_admin_user):
    """A signed-in user who isn't an administrator gets 403, not 401 (which means sign in again)."""
    await _setup(hass)
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "coin_catalog/save_coin", "coin": {"title": "x"}})
    coin_id = (await ws.receive_json())["result"]["coin_id"]
    hass_admin_user.groups = []
    client = await hass_client()
    import aiohttp
    form = aiohttp.FormData()
    form.add_field("file", b"\xff\xd8\xff\xe0fakejpeg", filename="a.jpg", content_type="image/jpeg")
    assert (await client.post(f"/api/coin_catalog/photo/{coin_id}/obverse", data=form)).status == 403


def test_photo_upload_renews_sign_in():
    """The upload renews an expired Home Assistant sign-in instead of failing with 401 (run in node)."""
    import json
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    if not node:
        return
    panel = Path(__file__).parent.parent / "custom_components" / "coin_catalog" / "frontend" / "coin-catalog-panel.js"
    script = (
        "let Cls; const calls = [];"
        "globalThis.HTMLElement = class { attachShadow() { this.shadowRoot = { querySelector: () => null, querySelectorAll: () => [] }; return this.shadowRoot; } };"
        "globalThis.customElements = { define(_n, c) { Cls = c; }, get() {} };"
        "globalThis.window = globalThis;"
        f"await import({json.dumps(panel.as_uri())});"
        # 1. Home Assistant's fetchWithAuth: first answer 401, then the token is renewed and it works.
        "let token = 'old';"
        "const auth = { data: { access_token: 'old' }, get expired() { return token === 'old'; }, async refreshAccessToken() { token = 'new'; this.data.access_token = 'new'; } };"
        "const p = new Cls();"
        "p._hass = { auth, fetchWithAuth: async (path, init) => { calls.push(['fwa', token]); return { status: token === 'old' ? 401 : 200, ok: token !== 'old' }; } };"
        "const a = await p._authFetch('/api/x', { method: 'POST' });"
        # 2. No fetchWithAuth: an expired token is renewed before sending.
        "token = 'old'; auth.data.access_token = 'old';"
        "globalThis.fetch = async (path, init) => { calls.push(['fetch', init.headers.Authorization]); return { status: 200, ok: true }; };"
        "p._hass = { auth };"
        "const b = await p._authFetch('/api/x', { method: 'POST' });"
        "console.log(JSON.stringify({ a: a.status, b: b.status, calls }));"
    )
    out = json.loads(subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert out["a"] == 200 and out["b"] == 200
    assert out["calls"] == [["fwa", "old"], ["fwa", "new"], ["fetch", "Bearer new"]]


def test_photo_drag_and_drop():
    """Dropping a photo on a box uploads it to that box; other files are turned down (run in node)."""
    import json
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    if not node:
        return
    panel = Path(__file__).parent.parent / "custom_components" / "coin_catalog" / "frontend" / "coin-catalog-panel.js"
    script = (
        "let Cls; const sent = [], toasts = [];"
        "globalThis.HTMLElement = class { attachShadow() { this.shadowRoot = { querySelector: () => null, querySelectorAll: () => [] }; return this.shadowRoot; } };"
        "globalThis.customElements = { define(_n, c) { Cls = c; }, get() {} };"
        "globalThis.window = globalThis;"
        f"await import({json.dumps(panel.as_uri())});"
        "const box = { dataset: { drop: 'reverse' }, on: {}, classList: { add() {}, remove() {} }, contains: () => false, addEventListener(t, f) { this.on[t] = f; } };"
        "const dlg = { on: {}, addEventListener(t, f) { this.on[t] = f; }, querySelectorAll: () => [box] };"
        "const p = new Cls(); Object.defineProperty(p, '_admin', { get: () => true });"
        "p._uploadPhoto = (id, slot, file) => sent.push([id, slot, file.name]); p._toast = (m) => toasts.push(m);"
        "p._bindPhotoDrop(dlg, 'c1');"
        "const ev = (file) => ({ dataTransfer: { types: ['Files'], files: [file] }, preventDefault() { this.stopped = true; }, stopPropagation() {} });"
        "const over = ev({}); box.on.dragover(over);"
        "box.on.drop(ev({ name: 'a.jpg', type: 'image/jpeg' }));"
        "box.on.drop(ev({ name: 'b.heic', type: 'image/heic' }));"
        "const outside = ev({}); dlg.on.drop(outside);"
        "console.log(JSON.stringify({ sent, toasts, over: over.stopped, outside: outside.stopped }));"
    )
    out = json.loads(subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert out["sent"] == [["c1", "reverse", "a.jpg"]]
    assert out["toasts"] == ["Use a JPEG, PNG or WebP photo"]
    assert out["over"] is True and out["outside"] is True


async def test_photo_signed_link(hass: HomeAssistant, hass_ws_client, hass_client, hass_client_no_auth):
    """The coin window shows photos through signed links; the whole query must be signed."""
    import aiohttp

    await _setup(hass)
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "coin_catalog/save_coin", "coin": {"title": "x"}})
    coin_id = (await ws.receive_json())["result"]["coin_id"]
    form = aiohttp.FormData()
    form.add_field("file", b"\xff\xd8\xff\xe0fakejpeg", filename="a.jpg", content_type="image/jpeg")
    assert (await (await hass_client()).post(f"/api/coin_catalog/photo/{coin_id}/obverse", data=form)).status == 200

    # What the panel does now: t= is part of the path it signs.
    await ws.send_json({"id": 2, "type": "auth/sign_path", "path": f"/api/coin_catalog/photo/{coin_id}/obverse?t=1", "expires": 60})
    signed = (await ws.receive_json())["result"]["path"]
    browser = await hass_client_no_auth()
    resp = await browser.get(signed)
    assert resp.status == 200 and (await resp.read()).startswith(b"\xff\xd8")
    # What 0.6.5 and earlier did: t= added after signing, which Home Assistant turns down.
    await ws.send_json({"id": 3, "type": "auth/sign_path", "path": f"/api/coin_catalog/photo/{coin_id}/obverse", "expires": 60})
    old = (await ws.receive_json())["result"]["path"] + "&t=1"
    assert (await browser.get(old)).status == 401


async def test_version_for_reload_notice(hass: HomeAssistant, hass_ws_client):
    """The page learns which version Home Assistant runs; it matches the manifest."""
    import json
    from pathlib import Path

    from custom_components.coin_catalog.const import VERSION

    manifest = json.loads((Path(__file__).parent.parent / "custom_components" / "coin_catalog" / "manifest.json").read_text())
    assert manifest["version"] == VERSION
    await _setup(hass)
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "coin_catalog/version"})
    assert (await ws.receive_json())["result"] == {"version": VERSION}
    await ws.send_json({"id": 2, "type": "coin_catalog/list"})
    assert (await ws.receive_json())["result"]["version"] == VERSION


def test_reload_notice_in_panel():
    """An open page that runs an older version shows the reload notice (run in node)."""
    import json
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    if not node:
        return
    panel = Path(__file__).parent.parent / "custom_components" / "coin_catalog" / "frontend" / "coin-catalog-panel.js"
    script = (
        "let Cls;"
        "globalThis.HTMLElement = class { attachShadow() { this.shadowRoot = { querySelector: () => null, querySelectorAll: () => [] }; return this.shadowRoot; } };"
        "globalThis.customElements = { define(_n, c) { Cls = c; }, get() {} };"
        "globalThis.window = globalThis;"
        f"await import({json.dumps(panel.as_uri() + '?v=0.6.6')});"
        "const p = new Cls(); let shown = 0; p._showUpdateNotice = () => { shown += 1; };"
        "p._hass = {}; let server = '0.6.6'; p._ws = async (t) => ({ version: server });"
        "await p._checkVersion(); const same = p._updateNotice();"
        "server = '0.6.7'; await p._checkVersion(); await p._checkVersion();"
        "console.log(JSON.stringify({ same, shown, notice: p._updateNotice() }));"
    )
    out = json.loads(subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert out["same"] == "" and out["shown"] == 1
    assert "Coin Catalog 0.6.7 is installed, but this page still runs 0.6.6" in out["notice"] and 'id="reload"' in out["notice"]


def test_enlarge_photo():
    """Clicking a photo in the coin window opens it large, with arrows between the coin's photos (run in node)."""
    import json
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    if not node:
        return
    panel = Path(__file__).parent.parent / "custom_components" / "coin_catalog" / "frontend" / "coin-catalog-panel.js"
    script = (
        "let Cls;"
        "const el = () => ({ on: {}, classList: { list: new Set(), add(c) { this.list.add(c); }, remove(c) { this.list.delete(c); }, toggle(c) { this.list.has(c) ? this.list.delete(c) : this.list.add(c); } },"
        "  addEventListener(t, f) { this.on[t] = f; } });"
        "const parts = {}; const zoom = { ...el(), open: false, showModal() { this.open = true; }, close() { this.open = false; },"
        "  set innerHTML(h) { this.html = h; for (const k of ['zoom-x', 'zoom-prev', 'zoom-next', 'zoom-img']) parts[k] = h.includes(`id=\"${k}\"`) ? el() : null; },"
        "  querySelector(sel) { return parts[sel.slice(1)]; } };"
        "globalThis.HTMLElement = class { attachShadow() { this.shadowRoot = { querySelector: (s) => (s === '#zoom' ? zoom : null), querySelectorAll: () => [] }; return this.shadowRoot; } };"
        "globalThis.customElements = { define(_n, c) { Cls = c; }, get() {} };"
        "globalThis.window = globalThis;"
        f"await import({json.dumps(panel.as_uri())});"
        "const p = new Cls(); p._schema = { photo_slots: ['obverse', 'reverse', 'edge', 'holder_front', 'holder_back', 'extra'] };"
        "p._data = { coins: [{ id: 'c1', photos: ['extra', 'obverse', 'reverse'] }] }; p._photoUrl = async (id, slot) => `/signed/${id}/${slot}`;"
        "await p._zoomPhoto('c1', 'reverse'); const first = { open: zoom.open, src: parts['zoom-img'].src, html: zoom.html };"
        "await parts['zoom-next'].on.click(); await new Promise((r) => setTimeout(r, 0)); const next = parts['zoom-img'].src;"
        "parts['zoom-img'].on.click(); const actual = zoom.classList.list.has('actual');"
        "zoom.onclick({ target: zoom }); const closed = !zoom.open;"
        "console.log(JSON.stringify({ first, next, actual, closed }));"
    )
    out = json.loads(subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert out["first"]["open"] is True and out["first"]["src"] == "/signed/c1/reverse"
    assert "2 of 3" in out["first"]["html"]
    assert out["next"] == "/signed/c1/extra"
    assert out["actual"] is True and out["closed"] is True


async def test_delete_coin_disk_work_in_executor(hass: HomeAssistant, hass_ws_client):
    """Deleting an item does its disk work off the event loop, with or without photos."""
    import shutil
    import threading

    entry = await _setup(hass)
    catalog = entry.runtime_data
    with_photo = await catalog.save_coin({"title": "a"})
    without = await catalog.save_coin({"title": "b"})
    folder = catalog.photo_dir / with_photo
    await hass.async_add_executor_job(lambda: (folder.mkdir(parents=True), (folder / "obverse.jpg").write_bytes(b"x")))
    threads = []
    real = shutil.rmtree

    def rmtree(*args, **kwargs):
        threads.append(threading.get_ident())
        return real(*args, **kwargs)

    with patch("custom_components.coin_catalog.catalog.shutil.rmtree", rmtree):
        await catalog.delete_coin(with_photo)
        await catalog.delete_coin(without)
    assert len(threads) == 2 and threading.get_ident() not in threads
    assert not await hass.async_add_executor_job(folder.exists)
    assert not catalog.data["coins"]


async def test_slow_services_do_not_stop_the_nightly_refresh(hass: HomeAssistant, aioclient_mock):
    """A timeout is a note in the refresh, for every service, and the other items still run."""
    import pytest

    from custom_components.coin_catalog.api import ApiError, NumistaClient
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    aioclient_mock.get("https://api.metalpriceapi.com/v1/latest", exc=TimeoutError())
    aioclient_mock.get(f"{NUM}/types/1", exc=TimeoutError())
    aioclient_mock.get(f"{PCGS}/coindetail/GetCoinFactsByGrade", exc=TimeoutError())
    entry = await _setup(hass, data={"metals_key": "m", "pcgs_token": "tok"})
    catalog = entry.runtime_data
    for number in ("7000", "7001"):
        await catalog.save_coin({"title": number, "pcgs_number": number, "grade": 65})
    result = await catalog.refresh_values()
    assert result["refreshed"] == 0
    assert len(result["notes"]) == 3 and all("no answer in time" in n for n in result["notes"])
    assert catalog.data["meta"]["last_refresh"]
    with pytest.raises(ApiError, match="no answer in time"):
        await NumistaClient(async_get_clientsession(hass), "k").coin_type("1")


async def test_garbled_answers_do_not_stop_the_nightly_refresh(hass: HomeAssistant, aioclient_mock):
    """A maintenance page or an empty answer is a note in the refresh, not a crash."""
    import pytest
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    from custom_components.coin_catalog.api import ApiError, MetalsClient, NumistaClient

    entry = await _setup(hass, data={"metals_key": "m", "pcgs_token": "tok"})
    catalog = entry.runtime_data
    for number in ("7000", "7001"):
        await catalog.save_coin({"title": number, "pcgs_number": number, "grade": 65})
    spot = "https://api.metalpriceapi.com/v1/latest"
    numista = NumistaClient(async_get_clientsession(hass), "k")
    for answer in ("<html>Down for maintenance</html>", "", "null", "[]", "5"):
        aioclient_mock.clear_requests()
        aioclient_mock.get(spot, text=answer)
        aioclient_mock.get(f"{PCGS}/coindetail/GetCoinFactsByGrade", text=answer)
        aioclient_mock.get(f"{NUM}/types/1", text=answer)
        aioclient_mock.get(f"{NUM}/types", text=answer)
        result = await catalog.refresh_values()
        assert result["refreshed"] == 0 and len(result["notes"]) == 3, answer
        assert all("unexpected answer" in n for n in result["notes"]), result
        for call in (numista.coin_type("1"), numista.search("morgan")):
            with pytest.raises(ApiError, match="unexpected answer"):
                await call
    for rates in ("[]", '{"USDXAU": "soon"}', '{"XAU": []}', "5"):
        aioclient_mock.clear_requests()
        aioclient_mock.get(spot, text='{"success": true, "rates": %s}' % rates)
        with pytest.raises(ApiError):
            await MetalsClient(async_get_clientsession(hass), "m").latest()


async def test_emptied_key_is_removed(hass: HomeAssistant):
    """A key entered at setup and emptied under Configure is no longer used or kept."""
    entry = await _setup(hass, data={"pcgs_token": "tok", "numista_key": "num", "metals_key": "met", "refresh_hour": 4})
    from custom_components.coin_catalog import async_setup_entry

    with patch("custom_components.coin_catalog.async_setup_entry", wraps=async_setup_entry) as setup:
        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(result["flow_id"], {"numista_key": "num", "metals_key": ""})
        assert result["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()
        assert setup.call_count == 1  # one save, one reload
    used = entry.runtime_data.options
    assert used["numista_key"] == "num"
    assert "pcgs_token" not in used and not used.get("metals_key")
    assert not {"pcgs_token", "numista_key", "metals_key"} & set(entry.data)
    # The form no longer offers the old key either.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    shown = {str(k): (k.description or {}).get("suggested_value") for k in result["data_schema"].schema}
    assert shown["pcgs_token"] is None and shown["numista_key"] == "num"


def test_numista_credit_links_are_web_addresses():
    """Only http and https addresses from Numista become links (run in node)."""
    import json
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    if not node:
        return
    panel = Path(__file__).parent.parent / "custom_components" / "coin_catalog" / "frontend" / "coin-catalog-panel.js"
    script = (
        "let Cls;"
        "globalThis.HTMLElement = class { attachShadow() { this.shadowRoot = { querySelector: () => null, querySelectorAll: () => [] }; return this.shadowRoot; } };"
        "globalThis.customElements = { define(_n, c) { Cls = c; }, get() {} };"
        "globalThis.window = globalThis;"
        f"await import({json.dumps(panel.as_uri())});"
        "const p = new Cls(); let html = ''; p._lookupBox = (h) => { html = h; }; p._readForm = () => ({ numista_id: '1' });"
        "const run = async (copyright_url, license_url) => {"
        " p._ws = async () => ({ title: 't', years: '', numista_id: '1', url: 'https://en.numista.com/1', picture_credits: [{ side: 'obverse', copyright: 'Ann', copyright_url, license: 'CC', license_url }] });"
        " await p._numistaShow(); return html; };"
        "console.log(JSON.stringify({ good: await run('https://a.example/', 'http://b.example/'), bad: await run('javascript:alert(1)', ' JavaScript:alert(2)') }));"
    )
    out = json.loads(subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert 'href="https://a.example/"' in out["good"] and 'href="http://b.example/"' in out["good"]
    assert "javascript:" not in out["bad"].lower() and "Ann" in out["bad"] and "CC" in out["bad"]


def test_change_log_has_this_version():
    import json
    from pathlib import Path

    root = Path(__file__).parent.parent
    version = json.loads((root / "custom_components/coin_catalog/manifest.json").read_text())["version"]
    log = (root / "CHANGELOG.md").read_text()
    assert log.index(f"## {version} (") == log.index("## ")
