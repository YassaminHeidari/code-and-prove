import pytest

from quotes.calculator import BusinessType
from quotes.history import QuoteHistory


def test_ids_start_at_1_and_increase():
    history = QuoteHistory()
    first = history.record(BusinessType.BAKERY, 250_000, 4)
    second = history.record(BusinessType.CONSULTANT, 0, 1)
    assert first.id == 1
    assert second.id == 2
    assert first.premium == 1300
    assert second.premium == 500


def test_get_returns_the_recorded_quote():
    history = QuoteHistory()
    quote = history.record(BusinessType.BAKERY, 250_000, 4)
    assert history.get(quote.id) == quote


def test_get_unknown_id_raises_key_error():
    with pytest.raises(KeyError):
        QuoteHistory().get(99)


def test_average_premium_per_type():
    history = QuoteHistory()
    history.record(BusinessType.BAKERY, 250_000, 4)   # 1300
    history.record(BusinessType.BAKERY, 0, 0)         # 600
    history.record(BusinessType.CONSULTANT, 0, 1)     # 500
    assert history.average_premium(BusinessType.BAKERY) == 950


def test_average_premium_with_no_quotes_is_none():
    assert QuoteHistory().average_premium(BusinessType.CONTRACTOR) is None


def test_quotes_are_immutable():
    quote = QuoteHistory().record(BusinessType.BAKERY, 250_000, 4)
    with pytest.raises(AttributeError):
        quote.premium = 0


def test_histories_are_independent():
    a = QuoteHistory()
    b = QuoteHistory()
    a.record(BusinessType.BAKERY, 250_000, 4)
    assert b.average_premium(BusinessType.BAKERY) is None
