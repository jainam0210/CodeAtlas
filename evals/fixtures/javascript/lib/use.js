import { Public as Parent } from "./api/index.js";
import * as other from "./rival.js";

export class Leaf extends Parent {
  run() {
    function shared() {
      return 3;
    }

    return shared() + this.work() + other.shared();
  }
}

export function cycleA(n) {
  return n ? cycleB(n - 1) : 0;
}

export function cycleB(n) {
  return n ? cycleA(n - 1) : 0;
}

export function dynamic(callbacks, key) {
  return callbacks[key]();
}
