"""Service levels: every placed order has an SLA limit (the same for all, or by the priority of its ORDER command). It
misses its SLA at the end of the tally step of its deadline tick (SPAN) or when its wait grows larger than its limit
(WAIT), unless it has terminated; it meets it when it enters SHIPPED before. `MISSED <order> <rest>` (by a parameter)
and report lines `SLA <prio> <limit> <met> <missed> <pending> <ended>`."""

from ..core_names import SHIPPED, TERMINATED
from ..feature import Feature


def sla_limits(params):
    """priority -> SLA limit."""
    limit = params["limit"]
    if params["tiers"] == "FLAT":
        return {1: limit, 2: limit, 3: limit}
    return {1: limit // 2, 2: limit, 3: limit + limit // 2}


class Sla(Feature):
    NAME = "sla"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.limits = sla_limits(params)
        self.placed = []  # orders with a PLACED event, in order number order
        self.prio = {}  # order -> the priority of its ORDER command
        self.missed = set()

    def on_order(self, order, fields):
        self.prio[order] = int(fields["prio"])

    def on_placed(self, order):
        self.placed.append(order)

    def misses(self, order):
        limit = self.limits[self.prio[order]]
        if self.params["clock"] == "SPAN":
            return self.sim.t >= order.created + limit
        return order.wait > limit

    def on_step(self, step):
        if step != "TALLY":
            return
        for order in self.placed:
            if order.state in TERMINATED or order in self.missed or not self.misses(order):
                continue
            self.missed.add(order)
            if self.params["events"] == "YES":
                self.sim.emit("MISSED", order.name, order.units() - order.shipped())

    def status(self, order):
        if order in self.missed:
            return "missed"
        if order.state == SHIPPED:
            return "met"
        return "ended" if order.state in TERMINATED else "pending"

    def report(self):
        lines = []
        for prio in (1, 2, 3):
            counts = {"met": 0, "missed": 0, "pending": 0, "ended": 0}
            for order in self.placed:
                if self.prio[order] == prio:
                    counts[self.status(order)] += 1
            lines.append(f"SLA {prio} {self.limits[prio]} {counts['met']} {counts['missed']} {counts['pending']} "
                         f"{counts['ended']}")
        return lines
