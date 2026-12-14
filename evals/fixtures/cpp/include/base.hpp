#pragma once

namespace base {
inline int shared() { return 1; }

class Base {
public:
    int work() { return shared(); }
};
}
