"""Caps: the lines of an order take at most `cap` units, in one allocation step or as allocated units, over all its
lines or per line; the fill rule works on the targets that the cap gives."""

from ..feature import Feature


class Caps(Feature):
    NAME = "caps"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.capped = {}  # order -> allocation steps in which a line of it got a target smaller than its need

    def room(self, allocated):
        """What the cap leaves to an order or a line that has `allocated` allocated units."""
        if self.params["scope"] == "HELD":
            return max(0, self.params["cap"] - allocated)
        return self.params["cap"]

    def allocate_instead(self, order):
        sim = self.sim
        lines = [line for line in order.lines if line.need() > 0]
        for f in sim.features:
            lines = f.line_order(order, lines)
        shared = self.params["per"] == "ORDER"
        left = self.room(order.alloc())  # what the order has left of its cap, when the cap is shared
        capped = False
        if sim.spec["fill"] == "ORDER":
            targets = []
            for line in lines:
                target = min(line.need(), left if shared else self.room(line.alloc))
                capped |= target < line.need()
                targets.append(target)
                left -= target
            if all(sim.available(line) >= target for line, target in zip(lines, targets)):
                for line, target in zip(lines, targets):
                    sim.take(line, target)
        else:
            for line in lines:
                need = line.need()
                target = min(need, left if shared else self.room(line.alloc))
                capped |= target < need
                if sim.spec["fill"] == "PARTIAL" or sim.available(line) >= target:
                    sim.take(line, target)
                left -= need - line.need()
        if capped:
            self.capped[order] = self.capped.get(order, 0) + 1
        return True

    def order_fields(self, order):
        return [self.capped.get(order, 0)]
