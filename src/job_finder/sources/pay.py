"""Pay a source states as numbers, written the way profession.hu writes it."""

_PERIODS = {
    "hourly": "/óra",
    "weekly": " heti",
    "monthly": " havi",
    "yearly": " éves",
    "annual": " éves",
}
MIN_YEARLY_FT = 2_000_000  # less than a year of the minimum wage


def pay_text(low: object, high: object, currency: object, period: object) -> str | None:
    """ "550 000 - 800 000 Ft havi": the app reads forints back as numbers and shows any
    other currency as written. A yearly figure in forints becomes a monthly one, so it
    compares with the others. None when no figure or no currency is stated."""
    amounts = [a for a in (low, high) if isinstance(a, int | float) and a > 0]
    if not amounts or not isinstance(currency, str) or not currency.strip():
        return None
    per = _PERIODS.get(str(period), "")
    if currency == "HUF":
        currency = "Ft"
        if per == " éves" and max(amounts) < MIN_YEARLY_FT:
            per = ""  # a month's pay labelled yearly: shown without a period
        elif per == " éves":
            amounts, per = [round(a / 12, -3) for a in amounts], " havi"
    figures = " - ".join(
        f"{round(a):,}".replace(",", " ") for a in dict.fromkeys(amounts)
    )
    return f"{figures} {currency}{per}"
