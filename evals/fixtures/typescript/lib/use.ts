import { Public as Parent } from "./api";
import * as other from "./rival";

export class Leaf extends Parent {
  run(): number {
    function shared(): number {
      return 3;
    }

    return shared() + this.work() + other.shared();
  }
}

export function cycleA(n: number): number {
  return n ? cycleB(n - 1) : 0;
}

export function cycleB(n: number): number {
  return n ? cycleA(n - 1) : 0;
}

export function dynamic(callbacks: Record<string, () => number>, key: string): number {
  return callbacks[key]();
}
