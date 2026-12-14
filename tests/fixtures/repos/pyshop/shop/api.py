"""HTTP API."""

from fastapi import FastAPI

from shop.services import OrderService

app = FastAPI()


@app.get("/orders/{order_id}")
def get_order(order_id: int) -> str:
    return OrderService().place([])


@app.post("/orders")
def create_order() -> str:
    service = OrderService()
    return service.place([1.0, 2.0])
