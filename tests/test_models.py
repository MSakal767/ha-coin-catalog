from custom_components.coin_catalog.models import Spot, clean_coin, enrich, melt_each, stats, suggest_metal


def test_clean_coin_types_and_defaults():
    c = clean_coin({"title": " 1921 Morgan ", "year": "1921", "grade": "63", "price_paid": "45.5", "slabbed": "yes", "junk": 1, "notes": ""})
    assert c == {"title": "1921 Morgan", "year": 1921, "grade": 63, "price_paid": 45.5, "slabbed": True, "status": "owned", "quantity": 1, "item_type": "Coin"}


def test_melt_morgan():
    spot = Spot(silver=30.0)
    coin = {"composition": "Silver", "fineness": 0.9, "weight_g": 26.73}
    assert melt_each(coin, spot) == round(26.73 * 0.9 / 31.1034768 * 30, 2)


def test_auto_value_never_below_melt():
    spot = Spot(silver=30.0)
    coin = {"title": "x", "composition": "Silver", "fineness": 0.9, "weight_g": 26.73, "manual_value": 5, "quantity": 2}
    out = enrich(coin, spot)
    assert out["value_from"] == "melt" and out["value_total"] == round(out["value_each"] * 2, 2)
    coin["manual_value"] = 100
    assert enrich(coin, spot)["value_from"] == "manual"
    coin["value_source"] = "PCGS"
    assert enrich(coin, spot)["value_each"] is None


def test_stats_and_sets():
    coins = [
        {"title": "a", "manual_value": 10, "price_paid": 4, "quantity": 3, "set_id": "s1"},
        {"title": "b", "status": "wanted", "manual_value": 99},
        {"title": "c", "status": "sold", "manual_value": 50},
        {"title": "d"},
    ]
    s = stats(coins, {"s1": {"name": "Lincoln", "target": 4}}, Spot())
    assert s["total_value"] == 30 and s["total_cost"] == 4 and s["gain"] == 26
    assert s["coin_count"] == 4 and s["wanted_count"] == 1 and s["unvalued_count"] == 1
    assert s["sets"]["s1"]["percent"] == 25.0


def test_gain_leaves_out_items_without_a_value():
    coins = [
        {"title": "valued", "manual_value": 100, "price_paid": 60},
        {"title": "no value yet", "price_paid": 25},
    ]
    s = stats(coins, {}, Spot())
    assert s["total_cost"] == 85 and s["unvalued_cost"] == 25
    assert s["gain"] == 40  # 100 - 60, not 100 - 85


def test_suggest_metal():
    assert suggest_metal("Quarter", 1964)["fineness"] == 0.9
    assert suggest_metal("Quarter", 1965) is None
    assert suggest_metal("Half dollar", 1967)["fineness"] == 0.4
    assert suggest_metal("Nickel", 1942) is None
    assert suggest_metal("Nickel", 1943)["composition"] == "Silver"


def test_mint_set_items():
    from custom_components.coin_catalog.models import new_mint_set
    s = new_mint_set("Uncirculated Mint Set", 2024, price_paid=27.5)
    assert s["title"] == "2024 Uncirculated Mint Set" and s["original_packaging"] and s["certificate_kept"]
    assert s["issuer"] == "United States Mint" and s["price_paid"] == 27.5
    # A coin drops mint-set-only fields; an unknown type becomes "Other set".
    c = clean_coin({"title": "x", "item_type": "Coin", "issuer": "United States Mint", "contents": "a"})
    assert "issuer" not in c and "contents" not in c
    assert clean_coin({"title": "x", "item_type": "Weird"})["item_type"] == "Other set"
    # Title fills itself for a set with a year.
    assert clean_coin({"item_type": "Proof Set", "year": 1999})["title"] == "1999 Proof Set"


def test_silver_set_melt_and_counts():
    spot = Spot(silver=30.0)
    s = {"title": "2025 Silver Proof Set", "item_type": "Silver Proof Set", "composition": "Silver", "metal_oz": 1.5, "manual_value": 20}
    out = enrich(s, spot)
    assert out["melt_total"] == 45.0 and out["value_from"] == "melt"
    st = stats([s, {"title": "coin", "manual_value": 1}], {}, spot)
    assert st["mint_set_count"] == 1 and st["coin_count"] == 1


def test_red_book_value():
    spot = Spot(silver=30.0)
    coin = {"title": "1921 Morgan", "composition": "Silver", "fineness": 0.9, "weight_g": 26.73,
            "redbook_number": " 7174 ", "redbook_value": "55", "pcgs_value": 80}
    c = clean_coin(coin)
    assert c["redbook_number"] == "7174" and c["redbook_value"] == 55.0
    # Auto: own value, then Red Book, then PCGS.
    assert enrich(c, spot)["value_from"] == "redbook" and enrich(c, spot)["value_each"] == 55
    assert enrich({**c, "manual_value": 60}, spot)["value_from"] == "manual"
    assert enrich({**c, "value_source": "PCGS"}, spot)["value_each"] == 80
    assert enrich({**c, "value_source": "Red Book", "manual_value": 60}, spot)["value_each"] == 55
    assert enrich({k: v for k, v in c.items() if k != "redbook_value"}, spot)["value_from"] == "pcgs"
    # Never below melt.
    assert enrich({**c, "redbook_value": 1}, spot)["value_from"] == "melt"
    # Mint sets keep both fields.
    s = clean_coin({"item_type": "Proof set", "year": 1999, "redbook_number": "PS-1999", "redbook_value": 40})
    assert s["redbook_value"] == 40 and s["redbook_number"] == "PS-1999"


def test_report_uses_red_book_when_pcgs_left_out():
    from custom_components.coin_catalog.report import build_report

    coins = [{"id": "a", "title": "1881-S Morgan", "grade": 65, "redbook_value": 275, "pcgs_value": 300,
              "composition": "Silver", "fineness": 0.9, "weight_g": 26.73}]
    html = build_report(coins, Spot(silver=30.0), photos=False)
    assert "$275.00" in html and "Red Book" in html and "$300.00" not in html
    assert "A Guide Book of United States Coins" in html
    html = build_report(coins, Spot(silver=30.0), photos=False, include_pcgs=True)
    assert "$275.00" in html  # Red Book still comes before PCGS
    plain = build_report([{"id": "b", "title": "x", "manual_value": 5}], Spot(), photos=False)
    assert "Guide Book" not in plain
