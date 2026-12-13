import random

from quotes.calculator import BusinessType, calculate_premium, max_employees_within_budget


def brute_force(business_type, revenue, budget):
    best = -1
    for employees in range(0, int(budget // 50) + 2):
        if calculate_premium(business_type, revenue, employees) <= budget:
            best = employees
    return best


def test_simple_case():
    # BAKERY, revenue 250,000: 600 + 500 + 50 * e <= 1300  ->  e <= 4
    assert max_employees_within_budget(BusinessType.BAKERY, 250_000, 1300) == 4


def test_minimum_premium_region():
    # CONSULTANT, revenue 0: premium is 500 for 0, 1 and 2 employees, then 550 for 3
    assert max_employees_within_budget(BusinessType.CONSULTANT, 0, 500) == 2


def test_budget_too_small():
    assert max_employees_within_budget(BusinessType.CONTRACTOR, 0, 1000) == -1


def test_matches_brute_force_on_random_inputs():
    rng = random.Random(42)
    for _ in range(300):
        business_type = rng.choice(list(BusinessType))
        revenue = rng.choice([0, rng.randint(0, 500_000)])
        budget = rng.randint(0, 3000)
        assert max_employees_within_budget(business_type, revenue, budget) == brute_force(business_type, revenue, budget), (business_type, revenue, budget)
