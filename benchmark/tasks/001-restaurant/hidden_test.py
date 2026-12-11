from quotes.calculator import BusinessType, calculate_premium


def test_restaurant_exists():
    assert BusinessType("restaurant") is BusinessType.RESTAURANT


def test_restaurant_premium_uses_base_price_900():
    # 900 + 250,000 * 0.002 + 4 * 50 = 1600
    assert calculate_premium(BusinessType.RESTAURANT, 250_000, 4) == 1600


def test_restaurant_base_price_alone():
    assert calculate_premium(BusinessType.RESTAURANT, 0, 0) == 900