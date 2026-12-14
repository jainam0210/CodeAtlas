"""Application services."""

import json

from shop.models import Order

from . import pricing


class OrderService:
    def place(self, items: list[float]) -> str:
        order = Order(1, items)
        order.save()
        price = pricing.apply_discount(order.total())
        return json.dumps({"price": price})

    def dynamic(self, name: str) -> object:
        return getattr(self, name)()
