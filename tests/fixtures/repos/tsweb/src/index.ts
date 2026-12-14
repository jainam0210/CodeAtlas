import express from "express";
import { formatPrice } from "@lib/format";
import { Cart } from "./cart";

const app = express();

app.get("/cart", (req, res) => {
  const cart = new Cart();
  cart.add(3);
  res.send(formatPrice(cart.total()));
});

export default app;
