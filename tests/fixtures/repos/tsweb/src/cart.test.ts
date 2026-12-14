import { Cart } from "./cart";

test("adds", () => {
  const cart = new Cart();
  cart.add(2);
  expect(cart.total()).toBe(2);
});
