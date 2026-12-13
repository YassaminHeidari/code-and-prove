import pytest

from quotes.calculator import BusinessType, calculate_multi_year_premium


def test_one_year_is_the_normal_premium():
    assert calculate_multi_year_premium(BusinessType.BAKERY, 250_000, 4, years=1) == 1300


def test_two_years():
    # 1300 + 1300 * 0.95 = 2535
    assert calculate_multi_year_premium(BusinessType.BAKERY, 250_000, 4, years=2) == 2535


def test_four_years():
    # 1300 + 1235 + 1173.25 + 1114.5875 = 4822.8375
    assert calculate_multi_year_premium(BusinessType.BAKERY, 250_000, 4, years=4) == 4822.84


def test_discount_is_capped_at_15_percent():
    # year 5 would be 0.95**4 = 18.5% off; the cap makes it 15% off: 1105
    assert calculate_multi_year_premium(BusinessType.BAKERY, 250_000, 4, years=5) == 5927.84


@pytest.mark.parametrize("years", [0, 6])
def test_years_out_of_range_are_rejected(years):
    with pytest.raises(ValueError):
        calculate_multi_year_premium(BusinessType.BAKERY, 250_000, 4, years=years)
