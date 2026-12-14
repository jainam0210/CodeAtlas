#include "api.h"
#include "left.h"

struct Leaf { Public parent; };

static int shared(const struct Leaf *self) {
    return self->parent.parent.value;
}

int read_leaf(const struct Leaf *self) {
    int result = shared(self);
    {
        int result = self->parent.parent.value;
        if (result < 0) return result;
    }
    return result;
}

int dynamic(int (*const callbacks[])(void), int index) {
    return callbacks[index]();
}
