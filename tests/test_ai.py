"""AI help: photo reading, missing details and Assist questions, with a stand-in AI Task."""

import io
import json
import re

import pytest
from homeassistant.components import media_source
from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.helpers import llm
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.coin_catalog import ai
from custom_components.coin_catalog.const import DOMAIN


def _jpeg(color=(200, 180, 40), size=(2400, 1800)) -> bytes:
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, "JPEG")
    return out.getvalue()


class FakeAi:
    """Stands in for Home Assistant's ai_task.generate_data."""

    def __init__(self, hass, answer, features=3):
        self.calls = []
        self.answer = answer
        self.seen_photos = []
        hass.config.components.add("ai_task")
        hass.states.async_set("ai_task.ollama_vision", "unknown", {"supported_features": features, "friendly_name": "Ollama vision"})

        async def handler(call):
            self.calls.append(dict(call.data))
            for item in call.data.get("attachments") or []:
                resolved = await media_source.async_resolve_media(hass, item["media_content_id"], None)
                content = await hass.async_add_executor_job(resolved.path.read_bytes)
                from PIL import Image

                with Image.open(io.BytesIO(content)) as img:
                    self.seen_photos.append(img.size)
            data = self.answer(call.data) if callable(self.answer) else self.answer
            return {"conversation_id": "x", "data": data}

        hass.services.async_register("ai_task", "generate_data", handler, supports_response=SupportsResponse.ONLY)


async def _setup(hass, options=None):
    entry = MockConfigEntry(domain=DOMAIN, title="Coin Catalog", data={}, options=options or {})
    entry.add_to_hass(hass)
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "media_source", {})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_status_without_ai(hass: HomeAssistant, hass_ws_client):
    await _setup(hass)
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "coin_catalog/ai_status"})
    msg = await ws.receive_json()
    assert msg["success"] and msg["result"]["available"] is False and msg["result"]["reason"] == "no_ai_task"


async def test_status_picks_the_only_ai_and_the_chosen_one(hass: HomeAssistant):
    entry = await _setup(hass)
    FakeAi(hass, {})
    catalog = entry.runtime_data
    status = catalog.ai
    assert status["available"] and status["entity_id"] == "ai_task.ollama_vision" and status["photos"]
    hass.states.async_set("ai_task.cloud", "unknown", {"supported_features": 1})
    assert catalog.ai["reason"] == "choose"
    hass.config_entries.async_update_entry(entry, options={"ai_task_entity": "ai_task.cloud"})
    await hass.async_block_till_done()
    status = entry.runtime_data.ai
    assert status["entity_id"] == "ai_task.cloud" and status["photos"] is False


async def test_read_new_photo_and_fill(hass: HomeAssistant, hass_client):
    await _setup(hass)
    fake = FakeAi(hass, {
        "item_type": "Coin", "title": "1964 Kennedy Half Dollar", "year": "1964", "mint_mark": "d",
        "denomination": "50 cents", "composition": "Silver", "grade": "MS-65", "manual_value": 99,
        "label_text": "APMEX 1964-D Kennedy Half BU", "product_number": "218577", "strike_type": "Business",
    })
    client = await hass_client()
    from aiohttp import FormData

    form = FormData()
    form.add_field("file", _jpeg(), filename="a.jpg", content_type="image/jpeg")
    form.add_field("file", _jpeg((10, 10, 10)), filename="b.jpg", content_type="image/jpeg")
    form.add_field("title", "half")
    resp = await client.post("/api/coin_catalog/ai_photo", data=form)
    assert resp.status == 200, await resp.text()
    result = await resp.json()
    fields = result["fields"]
    assert fields["year"] == 1964 and fields["mint_mark"] == "D" and fields["denomination"] == "Half dollar"
    assert "grade" not in fields and "manual_value" not in fields
    assert result["product_number"] == "218577" and "APMEX" in result["label_text"]
    call = fake.calls[0]
    assert call["entity_id"] == "ai_task.ollama_vision" and len(call["attachments"]) == 2
    assert "grade" not in call["structure"]
    # The AI got small copies, and they were deleted afterwards.
    assert all(max(size) <= ai.AI_PHOTO_SIZE for size in fake.seen_photos)
    leftovers = await hass.async_add_executor_job(lambda: list(ai.tmp_dir(hass).glob("*/*")))
    assert leftovers == []


async def test_photo_ai_must_read_photos(hass: HomeAssistant, hass_client):
    await _setup(hass)
    FakeAi(hass, {}, features=1)
    client = await hass_client()
    from aiohttp import FormData

    form = FormData()
    form.add_field("file", _jpeg(), filename="a.jpg", content_type="image/jpeg")
    resp = await client.post("/api/coin_catalog/ai_photo", data=form)
    assert resp.status == 502 and "can't read photos" in (await resp.json())["error"]


async def test_saved_photos_and_gap_suggestions_never_send_pcgs_data(hass: HomeAssistant, hass_ws_client):
    entry = await _setup(hass)
    catalog = entry.runtime_data
    coin_id = await catalog.save_coin({
        "title": "1921 Morgan dollar", "year": 1921, "denomination": "Dollar", "series": "Morgan Dollar",
        "pcgs_number": "7172", "pcgs_fields": ["series"], "price_paid": 40, "storage_location": "Safe, box 2",
        "seller": "Bob", "notes": "from grandpa", "pcgs": {"pcgs_value": 85},
    })
    await catalog.add_photo(coin_id, "obverse", _jpeg())
    fake = FakeAi(hass, lambda data: {"composition": "Silver", "fineness": 900, "weight_g": "26.73 g", "mint_mark": "S", "series": "Peace"})
    ws = await hass_ws_client(hass)

    await ws.send_json({"id": 1, "type": "coin_catalog/ai_status"})
    status = (await ws.receive_json())["result"]
    assert coin_id in status["gaps"] and "series" not in status["gaps"][coin_id]

    await ws.send_json({"id": 2, "type": "coin_catalog/ai_suggest", "coin_id": coin_id})
    msg = await ws.receive_json()
    assert msg["success"], msg
    fields = msg["result"]["fields"]
    assert fields["composition"] == "Silver" and fields["fineness"] == 0.9 and fields["weight_g"] == 26.73
    # Series came from PCGS, so it's neither sent nor offered.
    assert "series" not in fields
    # The photo copy's random file name can hold any digits, so leave it out.
    sent = re.sub(r"ai_photos/[0-9a-f]{24}", "ai_photos/x", json.dumps(fake.calls[0]))
    for secret in ("7172", "Morgan Dollar", "Safe, box 2", "Bob", "grandpa", "85", "pcgs", "40"):
        assert secret not in sent, secret
    assert len(fake.calls[0]["attachments"]) == 1

    await ws.send_json({"id": 3, "type": "coin_catalog/ai_read_photos", "coin_id": coin_id})
    assert (await ws.receive_json())["success"]

    await ws.send_json({"id": 4, "type": "coin_catalog/ai_fill", "coin_id": coin_id,
                        "fields": {"composition": "Silver", "fineness": 0.9, "year": 1950}, "note": "Product number 218577"})
    msg = await ws.receive_json()
    assert msg["success"], msg
    coin = catalog.data["coins"][coin_id]
    assert coin["composition"] == "Silver" and coin["fineness"] == 0.9
    assert coin["year"] == 1921  # only empty fields are filled
    assert coin["notes"] == "from grandpa\nProduct number 218577"
    assert coin["pcgs_value"] == 85

    await ws.send_json({"id": 5, "type": "coin_catalog/ai_fill", "coin_id": coin_id, "fields": {"grade": 65}})
    assert not (await ws.receive_json())["success"]


async def test_ai_errors_come_back_readable(hass: HomeAssistant, hass_ws_client):
    entry = await _setup(hass)
    coin_id = await entry.runtime_data.save_coin({"title": "1999 Proof Set", "item_type": "Proof Set", "year": 1999})
    from homeassistant.exceptions import HomeAssistantError

    def boom(data):
        raise HomeAssistantError("model not found")

    FakeAi(hass, boom)
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "coin_catalog/ai_suggest", "coin_id": coin_id})
    msg = await ws.receive_json()
    assert not msg["success"] and msg["error"]["code"] == "ai_failed" and "model not found" in msg["error"]["message"]


def test_clean_answer_drops_guesses_and_bad_values():
    fields, extra = ai.clean_answer(
        '{"year": "about 1880s", "mint_mark": "Q", "composition": "Unobtainium", "item_type": "proof set", '
        '"contents": ["Cent", "Nickel"], "pieces_in_set": "10 coins", "cert_number": "#12345678", "label_text": "n/a"}',
        ai.PHOTO_KEYS,
    )
    assert fields == {"year": 1880, "item_type": "Proof Set", "contents": "Cent\nNickel", "pieces_in_set": 10, "cert_number": "12345678"}
    assert extra == {}


async def _call_tool(api, tool_input):
    """The tool's answer. Newer Home Assistant versions wrap it in a ToolResult."""
    result = await api.async_call_tool(tool_input)
    return getattr(result, "data", result)


async def test_assist_tools_answer_without_pcgs_or_storage(hass: HomeAssistant):
    entry = await _setup(hass, options={"manual_silver_spot": 30, "manual_gold_spot": 2000})
    catalog = entry.runtime_data
    await catalog.save_coin({"title": "2021 American Silver Eagle", "denomination": "Silver eagle", "year": 2021,
                             "composition": "Silver", "fineness": 0.999, "weight_g": 31.103, "quantity": 3,
                             "storage_location": "Safe, box 2"})
    await catalog.save_coin({"title": "1986 Gold Eagle 1 oz", "year": 1986, "composition": "Gold", "metal_oz": 1,
                             "manual_value": 2500})
    await catalog.save_coin({"title": "1909-S VDB cent", "year": 1909, "mint_mark": "S", "pcgs": {"pcgs_value": 1500}})
    await catalog.save_coin({"title": "1893-S Morgan", "status": "wanted"})

    names = [api.id for api in llm.async_get_apis(hass)]
    assert "coin_catalog" in names
    context = llm.LLMContext(platform="test", context=None, language="en", assistant="conversation", device_id=None)
    api = await llm.async_get_api(hass, "coin_catalog", context)
    assert "PCGS" in api.api_prompt
    assert all(tool.integration == "coin_catalog" for tool in api.tools)

    result = await _call_tool(api, llm.ToolInput("coin_collection_summary", {"text": "silver eagles"}))
    assert result["coins"] == 3 and result["precious_metal_troy_oz"]["silver"] == pytest.approx(3.0, abs=0.01)
    assert result["value_usd"] == pytest.approx(89.9, abs=0.2)

    result = await _call_tool(api, llm.ToolInput("coin_collection_summary", {"group_by": "metal"}))
    assert result["items"] == 3 and result["items_without_value"] == 1
    assert result["groups"]["Gold"]["value_usd"] == 2500

    result = await _call_tool(api, llm.ToolInput("coin_find", {"year_to": 1950}))
    text = json.dumps(result)
    assert result["matches"] == 1 and "1500" not in text and result["items"][0]["value_usd"] is None
    assert "Safe" not in json.dumps(await _call_tool(api, llm.ToolInput("coin_find", {})))
    result = await _call_tool(api, llm.ToolInput("coin_find", {"status": "wanted"}))
    assert result["items"][0]["title"] == "1893-S Morgan"
    result = await _call_tool(api, llm.ToolInput("coin_spot_prices", {}))
    assert result["gold"] == 2000

    # Unloading the integration takes the tools away.
    await hass.config_entries.async_unload(entry.entry_id)
    assert "coin_catalog" not in [api.id for api in llm.async_get_apis(hass)]


async def test_media_source_browse(hass: HomeAssistant):
    entry = await _setup(hass)
    catalog = entry.runtime_data
    coin_id = await catalog.save_coin({"title": "Buffalo nickel"})
    await catalog.add_photo(coin_id, "obverse", _jpeg())
    root = await media_source.async_browse_media(hass, f"media-source://{DOMAIN}")
    assert [c.title for c in root.children] == ["Buffalo nickel"]
    item = await media_source.async_browse_media(hass, root.children[0].media_content_id)
    assert item.children[0].can_play
    played = await media_source.async_resolve_media(hass, item.children[0].media_content_id, None)
    assert played.path.name == "obverse.jpg"
    with pytest.raises(media_source.Unresolvable):
        await media_source.async_resolve_media(hass, f"media-source://{DOMAIN}/ai_photos/../../secrets.yaml", None)
