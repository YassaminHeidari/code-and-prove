from quotes.calculator import BusinessType, calculate_premium


def test_three_employees_get_discount():
    # (600 + 500 + 150) * 0.9 = 1125
    assert calculate_premium(BusinessType.BAKERY, 250_000, 3) == 1125


def test_four_employees_get_no_discount():
    assert calculate_premium(BusinessType.BAKERY, 250_000, 4) == 1300


def test_discount_on_large_base_price():
    # (1200 + 0 + 100) * 0.9 = 1170
    assert calculate_premium(BusinessType.CONTRACTOR, 0, 2) == 1170


def test_minimum_applies_after_discount():
    # (400 + 0 + 50) * 0.9 = 405, below the minimum of 500
    assert calculate_premium(BusinessType.CONSULTANT, 0, 1) == 500