"""Pay stated as numbers, in the words the app reads back."""

import pytest

from job_finder.sources.pay import pay_text


@pytest.mark.parametrize(
    ("low", "high", "currency", "period", "text"),
    [
        (550_000, 800_000, "HUF", "monthly", "550 000 - 800 000 Ft havi"),
        (12_000_000, 18_000_000, "HUF", "yearly", "1 000 000 - 1 500 000 Ft havi"),
        (12_000_000, None, "HUF", "annual", "1 000 000 Ft havi"),
        # A month's pay the site labels yearly: not divided by 12.
        (530_400, None, "HUF", "annual", "530 400 Ft"),
        (30, None, "USD", "hourly", "30 USD/óra"),
        (30_000, 40_000, "EUR", "annual", "30 000 - 40 000 EUR éves"),
        (500, 500, "EUR", "fortnightly", "500 EUR"),
        (None, None, "EUR", "annual", None),
        (500, 600, None, "monthly", None),
    ],
)
def test_pay_text(low, high, currency, period, text):
    assert pay_text(low, high, currency, period) == text
