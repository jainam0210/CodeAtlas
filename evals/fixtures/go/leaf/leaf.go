package leaf

import (
    "eval.example/fixture/api"
    other "eval.example/fixture/rival"
)

type Leaf struct{ api.Public }

func (self Leaf) Local() int { return 3 }

func (self Leaf) Run() int {
    result := self.Local()
    {
        result := api.Value() + other.Shared()
        if result < 0 {
            return result
        }
    }
    return result
}

func (self Leaf) CycleA(n int) int {
    if n == 0 {
        return 0
    }
    return self.CycleB(n - 1)
}

func (self Leaf) CycleB(n int) int {
    if n == 0 {
        return 0
    }
    return self.CycleA(n - 1)
}

func Dynamic(callbacks map[string]func() int, key string) int {
    return callbacks[key]()
}
