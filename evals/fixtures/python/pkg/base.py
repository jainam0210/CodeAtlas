def shared():
    return 1


class Base:
    def work(self):
        return shared()
