from shop.services import OrderService


def main() -> None:
    print(OrderService().place([3.0]))


if __name__ == "__main__":
    main()
