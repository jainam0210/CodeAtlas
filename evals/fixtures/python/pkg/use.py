from .api import Public as Parent
from . import rival as other


class Leaf(Parent):
    def run(self):
        def shared():
            return self.work()

        return shared() + other.shared()


def cycle_a(n):
    return cycle_b(n - 1) if n else 0


def cycle_b(n):
    return cycle_a(n - 1) if n else 0


def dynamic(callbacks, key):
    return callbacks[key]()
