package fixture.leaf;

import fixture.api.Public;
import static fixture.rival.Rival.shared;

public class Leaf extends Public {
    public int run() {
        class Local {
            int nested() { return 3; }
        }
        return this.local() + shared();
    }

    int local() { return 4; }

    int cycleA(int n) { return n == 0 ? 0 : this.cycleB(n - 1); }

    int cycleB(int n) { return n == 0 ? 0 : this.cycleA(n - 1); }

    public int dynamic(java.util.function.IntSupplier[] callbacks, int index) {
        return callbacks[index].getAsInt();
    }
}
