import pytest

from quotes.calculator import BusinessType, calculate_premium


def test_no_add_ons_keeps_old_result():
    assert calculate_premium(BusinessType.BAKERY, 250_000, 4) == 1300


def test_flood_adds_15_percent_of_base_price():
    # 1300 + 0.15 * 600 = 1390
    assert calculate_premium(BusinessType.BAKERY, 250_000, 4, add_ons=["flood"]) == 1390


def test_cyber_adds_300():
    assert calculate_premium(BusinessType.BAKERY, 250_000, 4, add_ons=["cyber"]) == 1600


def test_both_add_ons():
    assert calculate_premium(BusinessType.BAKERY, 250_000, 4, add_ons=["flood", "cyber"]) == 1690


def test_add_ons_come_after_minimum():
    # 400 + 0 + 50 = 450 -> minimum 500, then + 300 = 800
    assert calculate_premium(BusinessType.CONSULTANT, 0, 1, add_ons=["cyber"]) == 800


def test_unknown_add_on_is_rejected():
    with pytest.raises(ValueError):
        calculate_premium(BusinessType.BAKERY, 250_000, 4, add_ons=["earthquake"])