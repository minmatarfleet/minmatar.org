"""What an LP corp's prices have to respect, on its screen and in Undo."""

PRICE_FIELDS = {"default_isk_per_lp", "sell_isk_per_lp", "volume_discounts"}


def price_problem(buy: int, sell: int | None, discounts) -> str | None:
    """Why these prices can't be right, for the person setting them."""
    if sell is None:
        return "Set what we sell at first." if discounts else None
    if sell < buy:
        return "We'd sell for less than we pay."
    last = sell
    for from_lp, rate in discounts:
        if rate >= last:
            return f"{from_lp:,} LP or more must cost less than {last:,}."
        if rate < buy:
            return (
                f"At {from_lp:,} LP we'd sell for less than we pay "
                f"({buy:,})."
            )
        last = rate
    return None
