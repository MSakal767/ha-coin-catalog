import pytest
from custom_components.coin_catalog.package import normalize_gtin, upce_to_upca, guess_from_title, package_template, gtin_key

def test_normalize():
    assert normalize_gtin("704785030053") == "704785030053"
    assert normalize_gtin("0704785030053") == "704785030053"     # EAN-13 form of a UPC-A
    assert normalize_gtin("0 704785 030053") == "704785030053"
    assert normalize_gtin("704785030054") is None                # bad check digit
    assert normalize_gtin("4002293401102") == "4002293401102"     # EAN-13
    assert normalize_gtin("96385074") == "96385074"               # EAN-8
    assert upce_to_upca("01234565") == "012345000065"
    assert normalize_gtin("01234565", upc_e=True) == "012345000065"
    assert normalize_gtin("abc") is None and normalize_gtin(None) is None
    assert gtin_key("704785030053") == "00704785030053"

@pytest.mark.parametrize("title,expect", [
    ("2003 U.S. Mint Set", {"item_type": "Uncirculated Mint Set", "year": 2003, "title": "2003 Uncirculated Mint Set", "issuer": "United States Mint"}),
    ("2001 Silver Proof Set U.S. Mint Original Government Packaging Collectible", {"item_type": "Silver Proof Set", "year": 2001}),
    ("2009 Clad Proof Set U.S. Mint Original Government Packaging OGP COA", {"item_type": "Clad Proof Set", "year": 2009}),
    ("2002-S U.S. Mint 50 State Quarters Proof Set With Mint Box & COA", {"item_type": "Proof Set", "year": 2002}),
    ("2006 American Eagle One Ounce Silver Proof Dollar W Mint Mark", {"item_type": "Coin", "year": 2006, "denomination": "Silver eagle", "composition": "Silver", "strike_type": "Proof"}),
    ("2014-w Proof Silver Eagle Mint Presentation Box W/coa, Velvet Clam Shell No Coin", {"item_type": "Coin", "mint_mark": "W"}),
    ("2019 W And 2020 W Congratulations Sets (2) 1 Oz. Proof Silver American Eagles", {"item_type": "American Eagle Set", "year": 2019}),
    ("Living Proof Full Shampoo Conditioner & Thickening Creme Set", {"item_type": "Other set"}),
])
def test_guess(title, expect):
    out = guess_from_title(title, None, "704785030053")
    for k, v in expect.items():
        assert out.get(k) == v, (k, out)

def test_template_skips_copy_details():
    coin = {"title": "2003 Uncirculated Mint Set", "item_type": "Uncirculated Mint Set", "year": 2003, "issuer": "United States Mint",
            "pieces_in_set": 20, "contents": "a\nb", "price_paid": 25, "purchase_date": "2024-01-01", "grade": 65,
            "order_number": "X1", "status": "owned", "notes": "mine", "package_barcode": "704785030053", "photos": ["obverse"]}
    t = package_template(coin)
    assert t == {"title": "2003 Uncirculated Mint Set", "item_type": "Uncirculated Mint Set", "year": 2003, "issuer": "United States Mint",
                 "pieces_in_set": 20, "contents": "a\nb", "package_barcode": "704785030053"}
