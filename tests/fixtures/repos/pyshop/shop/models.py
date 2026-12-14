"""Domain models."""


class Base:
    """Persistence base class."""

    def save(self) -> None:
        self.validate()

    def validate(self) -> None:
        return None


class Order(Base):
    """An order with line items."""

    def __init__(self, order_id: int, items: list[float]) -> None:
        self.order_id = order_id
        self.items = items

    def total(self) -> float:
        return sum(self.items)

    def save(self) -> None:
        super().save()
        self.validate()
