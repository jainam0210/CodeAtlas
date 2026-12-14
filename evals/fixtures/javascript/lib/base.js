export function shared() {
  return 1;
}

export class Base {
  work() {
    return shared();
  }
}
