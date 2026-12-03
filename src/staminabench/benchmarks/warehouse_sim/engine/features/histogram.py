"""Wait histogram: report lines `HIST <low> <high> <orders> <percent>`, one per bucket of `width` ticks from 0 up to
the bucket of the largest wait of the placed orders, where the wait is the report's wait, the ticks from placing to
finish (or to the end) or the ticks from placing to the first SHIP event (or to the end), and an order counts in its own
bucket (EACH) or in every bucket from the one of its wait on (UPTO)."""

from ..feature import Feature


class Histogram(Feature):
    NAME = "histogram"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.placed = []  # orders with a PLACED event, in order number order
        self.shipped = {}  # order -> the tick of its first SHIP event

    def on_placed(self, order):
        self.placed.append(order)

    def on_ship(self, order, units):
        self.shipped.setdefault(order, self.sim.t)

    def wait(self, order):
        if self.params["wait"] == "REPORT":
            return order.wait
        if self.params["wait"] == "SHIP":
            return self.shipped.get(order, self.sim.t) - order.created
        end = self.sim.t if order.finish is None else order.finish
        return end - order.created

    def report(self):
        if not self.placed:
            return []
        waits = [self.wait(o) for o in self.placed]
        width = self.params["width"]
        lines = []
        for k in range(max(waits) // width + 1):
            low, high = k * width, k * width + width - 1
            if self.params["count"] == "EACH":
                n = sum(low <= w <= high for w in waits)
            else:
                n = sum(w <= high for w in waits)
            lines.append(f"HIST {low} {high} {n} {n * 100 // len(waits)}")
        return lines
