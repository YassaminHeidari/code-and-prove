import pytest

from quotes.calculator import BusinessType, calculate_premium


def test_lowercase_name_is_accepted():
    assert calculate_premium("bakery", 250_000, 4) == 1300


def test_name_is_case_insensitive():
    assert calculate_premium("BaKeRy", 250_000, 4) == 1300


def test_enum_still_works():
    assert calculate_premium(BusinessType.BAKERY, 250_000, 4) == 1300


def test_unknown_name_is_rejected_with_its_name():
    with pytest.raises(ValueError, match="florist"):
        calculate_premium("florist", 250_000, 4)
