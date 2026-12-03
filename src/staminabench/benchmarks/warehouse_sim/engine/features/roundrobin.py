"""Roundrobin: the allocation policy ROUND. The orders that take part, ranked by number, take units in rounds: in each
round every order that still needs units takes one turn, in which it takes at most `quantum` units (over all its lines
or per line), and the rounds go on while some order takes a unit. With SNAKE, every second round goes backwards."""

from ..feature import Feature
from .prorata import count_capped, fill_targets, ordered_lines


class Roundrobin(Feature):
    NAME = "roundrobin"
    POLICIES = ("ROUND",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.rounds = 0  # rounds in which an order took a unit, over the run
        self.most = 0  # the most such rounds in one allocation step

    def rank(self, orders):
        return sorted(orders, key=lambda o: o.number)

    def turn(self, order, taken):
        """One turn of `order`: it takes at most `quantum` units. Returns the units taken and whether the cap made a
        target smaller."""
        lines = ordered_lines(self.sim, order)
        quantum = self.params["quantum"]
        if self.params["per"] == "LINE":
            return fill_targets(self.sim, order, lines, {line: quantum for line in lines}, None, taken)
        return fill_targets(self.sim, order, lines, None, quantum, taken)

    def allocation_instead(self, orders):
        sim = self.sim
        if sim.spec["policy"] != "ROUND":
            return False
        taken = {}  # order or line -> units taken in this step
        capped = set()
        rounds = 0
        while True:
            turns = orders[::-1] if self.params["order"] == "SNAKE" and rounds % 2 == 1 else orders
            took = 0
            for order in turns:
                if not sim.takes_part(order):
                    continue
                units, cut = self.turn(order, taken)
                took += units
                if cut:
                    capped.add(order)
                for f in sim.features:
                    f.on_allocated(order)
            if took == 0:
                break
            rounds += 1
        for order in sorted(capped, key=lambda o: o.number):
            count_capped(sim, order)
        self.rounds += rounds
        self.most = max(self.most, rounds)
        return True

    def report(self):
        return [f"ROUNDS {self.rounds} {self.most}"]
