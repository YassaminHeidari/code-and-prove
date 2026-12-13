import pytest

from quotes.calculator import BusinessType, calculate_premium


def test_revenue_above_limit_is_rejected():
    with pytest.raises(ValueError):
        calculate_premium(BusinessType.BAKERY, 50_000_001, 4)


def test_revenue_at_limit_is_allowed():
    # 600 + 50,000,000 * 0.002 + 0 = 100600
    assert calculate_premium(BusinessType.BAKERY, 50_000_000, 0) == 100600


def test_normal_revenue_unchanged():
    assert calculate_premium(BusinessType.BAKERY, 250_000, 4) == 1300
