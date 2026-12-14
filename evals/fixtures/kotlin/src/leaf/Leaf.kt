package fixture.leaf

import fixture.api.Public as Parent
import fixture.rival.shared as other

class Leaf : Parent() {
    fun run(): Int {
        fun shared(): Int = 4
        return shared() + other() + this.local()
    }

    fun local(): Int = 5

    fun cycleA(n: Int): Int = if (n == 0) 0 else this.cycleB(n - 1)

    fun cycleB(n: Int): Int = if (n == 0) 0 else this.cycleA(n - 1)
}

fun dynamic(callbacks: Array<() -> Int>, index: Int): Int = callbacks[index]()
