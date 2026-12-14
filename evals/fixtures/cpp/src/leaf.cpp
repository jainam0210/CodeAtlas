#include "api.hpp"
#include "rival.hpp"

namespace other = rival;

class Leaf : public api::Public {
public:
    int run() {
        struct Local {
            int read() { return 3; }
        };
        return this->local() + other::shared();
    }

    int local() { return 4; }

    int cycleA(int n) { return n ? this->cycleB(n - 1) : 0; }

    int cycleB(int n) { return n ? this->cycleA(n - 1) : 0; }
};

int dynamic(int (*const callbacks[])(), int index) {
    return callbacks[index]();
}
