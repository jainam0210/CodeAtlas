"""Pricing rules."""

DISCOUNT = 0.1


def apply_discount(amount: float) -> float:
    """Apply the store-wide discount."""
    return round(amount * (1 - DISCOUNT), 2)
