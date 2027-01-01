"""What PCGS's End-User License Agreement asks for (0.7.6).

Own-use notes on exports and backups, PCGS's logo from the owner's own file,
and removing all PCGS data when the owner stops using PCGS.
"""

import io
import json
import zipfile
from pathlib import Path

from homeassistant.core import HomeAssistant

from .test_integration import _pcgs_valued_coin, _setup

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 24
NOTE = "For your own use only"
CREDIT = "the Data is obtained from and is subject to a license agreement with Collectors Universe, Inc. and its divisions PCGS and PSA."


async def _send(ws, n, type_, **kw):
    await ws.send_json({"id": n, "type": f"coin_catalog/{type_}", **kw})
    msg = await ws.receive_json()
    assert msg["success"], msg
    return msg["result"]


async def test_export_with_pcgs_data_says_own_use_and_imports_back(hass: HomeAssistant, hass_ws_client, aioclient_mock):
    ws, coin_id = await _pcgs_valued_coin(hass, hass_ws_client, aioclient_mock)
    exported = (await _send(ws, 10, "export_csv", kind="all"))["csv"]
    first, second, header = exported.splitlines()[:3]
    assert first.lstrip('"').startswith(f"# {NOTE}") and "PCGS data" in first
    assert "https://www.pcgs.com" in second and CREDIT in second
    assert header.startswith("id,")

    # Importing the same export updates the item; the note lines are skipped.
    result = await _send(ws, 11, "import_csv", csv=exported)
    assert result["updated"] == 1 and result["added"] == 0 and result["skipped"] == 0
    # With a byte order mark, as some spreadsheets save it.
    result = await _send(ws, 12, "import_csv", csv="\ufeff" + exported)
    assert result["updated"] == 1 and result["added"] == 0


async def test_export_without_pcgs_data_has_no_note(hass: HomeAssistant, hass_ws_client):
    await _setup(hass)
    ws = await hass_ws_client(hass)
    await _send(ws, 1, "save_coin", coin={"title": "1964 Kennedy half", "manual_value": 12})
    exported = (await _send(ws, 2, "export_csv", kind="all"))["csv"]
    assert exported.startswith("id,") and NOTE not in exported


async def test_backup_with_pcgs_data_says_own_use(hass: HomeAssistant, hass_ws_client, hass_client, aioclient_mock):
    ws, _ = await _pcgs_valued_coin(hass, hass_ws_client, aioclient_mock)
    client = await hass_client()
    data = await (await client.get("/api/coin_catalog/backup")).read()
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        notice = zf.read("PCGS-DATA-OWN-USE-ONLY.txt").decode()
        catalog = json.loads(zf.read("catalog.json"))
    assert NOTE in notice and CREDIT in notice
    assert NOTE in catalog["pcgs_notice"]

    # The backup still restores as before.
    await _send(ws, 20, "remove_pcgs_data")
    data2 = await (await client.get("/api/coin_catalog/backup")).read()
    with zipfile.ZipFile(io.BytesIO(data2)) as zf:
        assert "PCGS-DATA-OWN-USE-ONLY.txt" not in zf.namelist()
        assert "pcgs_notice" not in json.loads(zf.read("catalog.json"))


async def test_pcgs_logo_from_owner_file(hass: HomeAssistant, hass_ws_client, hass_client, hass_client_no_auth, aioclient_mock):
    ws, _ = await _pcgs_valued_coin(hass, hass_ws_client, aioclient_mock)
    schema = await _send(ws, 10, "schema")
    assert schema["pcgs_logo_url"] is None and NOTE in schema["pcgs_own_use_note"]
    anon = await hass_client_no_auth()
    assert (await anon.get("/api/coin_catalog/pcgs_logo")).status == 404

    folder = Path(hass.config.path("coin_catalog"))
    await hass.async_add_executor_job(lambda: folder.mkdir(parents=True, exist_ok=True))
    logo = folder / "pcgs_logo.png"
    await hass.async_add_executor_job(logo.write_bytes, PNG)
    try:
        schema = await _send(ws, 11, "schema")
        assert schema["pcgs_logo_url"].startswith("/api/coin_catalog/pcgs_logo?v=")
        resp = await anon.get("/api/coin_catalog/pcgs_logo")
        assert resp.status == 200 and resp.headers["Content-Type"] == "image/png"
        assert await resp.read() == PNG

        client = await hass_client()
        html = await (await client.get("/api/coin_catalog/report?pcgs=1")).text()
        assert 'class="pcgslogo" src="/api/coin_catalog/pcgs_logo"' in html
        html = await (await client.get("/api/coin_catalog/report")).text()
        assert "pcgslogo" not in html.split("<body", 1)[1]  # no PCGS values, no PCGS credit
    finally:
        await hass.async_add_executor_job(logo.unlink)


async def test_remove_all_pcgs_data_resets_value_source(hass: HomeAssistant, hass_ws_client, aioclient_mock):
    ws, coin_id = await _pcgs_valued_coin(hass, hass_ws_client, aioclient_mock)
    catalog = hass.config_entries.async_entries("coin_catalog")[0].runtime_data
    catalog.data["coins"][coin_id]["value_source"] = "PCGS"
    await _send(ws, 12, "remove_pcgs_data")
    coin = (await _send(ws, 13, "list"))["coins"][0]
    assert coin["value_source"] == "Auto"
    assert "pcgs_value" not in coin and "pcgs_link" not in coin


def test_panel_notes_and_logo_setting():
    root = Path(__file__).parent.parent / "custom_components" / "coin_catalog" / "frontend"
    panel = (root / "coin-catalog-panel.js").read_text()
    help_text = (root / "help.js").read_text()
    assert "const PCGS_LOGO_URL" not in panel and "this._schema.pcgs_logo_url" in panel
    assert panel.count("this._usesPcgs() ? this._ownUseNote()") == 2  # export and backup
    assert "Remove all PCGS data" in panel and "Remove all PCGS data" in help_text
    assert "pcgs_logo.png" in help_text
    assert "NGC, Numista, MetalpriceAPI or UPCitemdb" in panel


def test_support_link():
    root = Path(__file__).parent.parent
    link = "https://buymeacoffee.com/msakal767"
    assert (root / ".github" / "FUNDING.yml").read_text().strip() == "buy_me_a_coffee: msakal767"
    assert link in (root / "README.md").read_text()
    help_text = (root / "custom_components" / "coin_catalog" / "frontend" / "help.js").read_text()
    assert f'href="{link}" target="_blank" rel="noopener noreferrer"' in help_text
    # Only on the Help page, away from the PCGS credit and PCGS values.
    panel = (root / "custom_components" / "coin_catalog" / "frontend" / "coin-catalog-panel.js").read_text()
    assert "buymeacoffee" not in panel
