from quotes.calculator import BusinessType, calculate_premium, premium_breakdown


def test_breakdown_parts():
    b = premium_breakdown(BusinessType.BAKERY, 250_000, 4)
    assert b.base_price == 600
    assert b.revenue_part == 500
    assert b.employee_part == 200
    assert b.minimum_applied is False
    assert b.total == 1300


def test_breakdown_when_minimum_applies():
    b = premium_breakdown(BusinessType.CONSULTANT, 0, 1)
    assert b.minimum_applied is True
    assert b.total == 500


def test_calculate_premium_matches_breakdown():
    cases = [
        (BusinessType.BAKERY, 250_000, 4),
        (BusinessType.CONTRACTOR, 1_234_567, 13),
        (BusinessType.CONSULTANT, 0, 0),
        (BusinessType.CONSULTANT, 33_333, 1),
    ]
    for business_type, revenue, employees in cases:
        assert calculate_premium(business_type, revenue, employees) == premium_breakdown(business_type, revenue, employees).total
