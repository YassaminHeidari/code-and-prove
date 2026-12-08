from enum import Enum


EMPLOYEE_RATE = 50
REVENUE_RATE = 0.002
MINIMUM_PREMIUM = 500


class BusinessType(Enum):
    BAKERY = "bakery"
    CONTRACTOR = "contractor"
    CONSULTANT = "consultant"


BASE_PRICES = {
    BusinessType.BAKERY: 600,
    BusinessType.CONTRACTOR: 1200,
    BusinessType.CONSULTANT: 400,
}


def calculate_premium(business_type: BusinessType, yearly_revenue: float, employees: int) -> float:
    if yearly_revenue < 0:
        raise ValueError("yearly_revenue must not be negative")
    if employees < 0:
        raise ValueError("employees must not be negative")
    base_price = BASE_PRICES[business_type]
    revenue_part = yearly_revenue * REVENUE_RATE
    employee_part = employees * EMPLOYEE_RATE
    premium = base_price + revenue_part + employee_part
    premium = max(premium, MINIMUM_PREMIUM)
    return round(premium, 2)