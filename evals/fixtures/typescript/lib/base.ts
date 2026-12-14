export function shared(): number {
  return 1;
}

export class Base {
  work(): number {
    return shared();
  }
}
