"""Quotas: at most `quota` units of an item are allocated in one allocation step: a line takes at most what is left of
the quota of the lot's item (HARD), or, once an order's allocation used up the quota of an item, the orders allocated
after it take nothing of that item (SOFT). With exempt URGENT, the lines of orders of priority 1 are not limited, but
their units count."""

from ..feature import Feature


class Quotas(Feature):
    NAME = "quotas"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.used = {}  # item -> units allocated in the current allocation step
        self.closed = set()  # SOFT: items whose quota an order allocated before used up in the current step
        self.full = {}  # item -> allocation steps at whose end its quota was used up

    def left(self, item):
        return max(0, self.params["quota"] - self.used.get(item, 0))

    def limited(self, line):
        return not (self.params["exempt"] == "URGENT" and line.order.prio == 1)

    def before_step(self, step):
        if step == "ALLOCATION":
            self.used = {}
            self.closed = set()

    def on_step(self, step):
        if step != "ALLOCATION":
            return
        for item, units in self.used.items():
            if units >= self.params["quota"]:
                self.full[item] = self.full.get(item, 0) + 1

    def on_alloc(self, task):
        self.used[task.lot.item] = self.used.get(task.lot.item, 0) + task.units

    def on_allocated(self, order):
        self.closed |= {item for item in self.used if self.left(item) == 0}

    def usable(self, lot, line):
        return self.params["mode"] == "HARD" or not self.limited(line) or lot.item not in self.closed

    def offer(self, lot, line, units):
        if self.params["mode"] == "SOFT" or not self.limited(line):
            return units
        return min(units, self.left(lot.item))

    def line_units(self, line, units):
        if self.params["mode"] == "SOFT" or not self.limited(line):
            return units
        offers = {}
        for lot in self.sim.taking_lots(line):
            offers[lot.item] = offers.get(lot.item, 0) + self.sim.offer(lot, line)
        return units - sum(max(0, k - self.left(item)) for item, k in offers.items())

    def item_fields(self, item):
        return [self.full.get(item, 0)]
