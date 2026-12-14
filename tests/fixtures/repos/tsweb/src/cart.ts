import { formatPrice } from "./lib";

/** A shopping cart. */
export class Cart {
  private items: number[] = [];

  add(n: number): void {
    this.items.push(n);
  }

  total(): number {
    return this.items.reduce((a, b) => a + b, 0);
  }

  describe(): string {
    return formatPrice(this.total());
  }
}
