import dataclasses

import pytest

from quotes.calculator import BusinessType, PricingConfig, calculate_premium


def test_default_config_keeps_old_results():
    assert calculate_premium(BusinessType.BAKERY, 250_000, 4) == 1300
    assert calculate_premium(BusinessType.CONSULTANT, 1, 1) == 500


def test_default_config_values():
    config = PricingConfig()
    assert config.employee_rate == 50
    assert config.revenue_rate == 0.002
    assert config.minimum_premium == 500


def test_custom_minimum_is_used():
    config = PricingConfig(minimum_premium=1000)
    # 400 + 0 + 50 = 450, below the custom minimum of 1000
    assert calculate_premium(BusinessType.CONSULTANT, 0, 1, config=config) == 1000


def test_custom_employee_rate_is_used():
    config = PricingConfig(employee_rate=100)
    # 600 + 500 + 4 * 100 = 1500
    assert calculate_premium(BusinessType.BAKERY, 250_000, 4, config=config) == 1500


def test_config_is_frozen():
    config = PricingConfig()
    with pytest.raises(dataclasses.FrozenInstanceError):
        config.minimum_premium = 0
