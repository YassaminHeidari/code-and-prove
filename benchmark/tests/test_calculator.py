import pytest

from quotes.calculator import BusinessType, calculate_premium


def test_bakery_premium():
    result = calculate_premium(BusinessType.BAKERY, 250_000, 4)
    assert result == 1300


def test_negative_revenue_is_rejected():
    with pytest.raises(ValueError):
        calculate_premium(BusinessType.BAKERY, -1, 1)

def test_negative_employee_is_rejected():
    with pytest.raises(ValueError):
        calculate_premium(BusinessType.BAKERY, 1, -1)

def test_minimum_premium():
    result = calculate_premium(BusinessType.CONSULTANT, 1, 1)
    assert result == 500