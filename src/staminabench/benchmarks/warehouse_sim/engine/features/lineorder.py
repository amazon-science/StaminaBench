"""Lineorder: the lines of an order are allocated in the order of a line rule instead of line order."""

from ..feature import Feature


class Lineorder(Feature):
    NAME = "lineorder"

    def line_order(self, order, lines):
        rule = self.params["rule"]
        if rule == "REVERSE":
            return lines[::-1]
        if rule == "LARGEST":
            return sorted(lines, key=lambda line: -line.need())
        return sorted(lines, key=self.sim.available)  # SCARCE
