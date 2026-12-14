import json

import pytest

from helpdesk.tools import check_stock, get_order, run_tool


def test_get_order_hides_customer_details():
    order = get_order("SM1024")
    assert order["status"] == "shipping"
    assert "0901234567" not in json.dumps(order) and "customer" not in order


def test_unknown_order_returns_a_hint():
    result = get_order("SM9999")
    assert "SM9999" in result["error"] and result["hint"]


def test_check_stock_by_size():
    [product] = check_stock("áo sơ mi trắng", "M")["products"]
    assert product["quantity"] == 3


def test_check_stock_ignores_accents_and_returns_every_match():
    assert len(check_stock("ao so mi")["products"]) == 2


def test_stock_search_accepts_punctuation_and_lowercase_size():
    [product] = check_stock("  Áo, sơ mi trắng!  ", " m ")["products"]
    assert product["quantity"] == 3 and product["size"] == "M"


def test_out_of_stock_differs_from_size_not_offered():
    [sold_out] = check_stock("váy maxi", "M")["products"]
    [not_offered] = check_stock("váy maxi", "XL")["products"]
    assert sold_out["availability"] == "tạm hết hàng"
    assert not_offered["offered_sizes"] == ["S", "M", "L"]
    assert not_offered["in_stock_sizes"] == ["S", "L"]
    assert not_offered["availability"] == "mẫu này không sản xuất size XL; các size sản xuất: S, M, L; các size đang còn hàng: S, L"


def test_unknown_product_lists_what_the_shop_sells():
    assert "Váy maxi linen be" in check_stock("giày")["available_products"]


@pytest.mark.parametrize("name, arguments", [
    ("refund_order", "{}"),
    ("get_order", "không phải json"),
    ("get_order", "{}"),
    ("get_order", '{"order_id": "1024"}'),
    ("check_stock", '{"product": "áo", "size": "XXL"}'),
    ("check_stock", '{"product": "   "}'),
    ("check_stock", '{"product": "?!"}'),
])
def test_bad_calls_return_error_and_hint(name, arguments):
    result = run_tool(name, arguments)
    assert result["error"] and result["hint"]
