"""Pickorder: the turn order in which the picking step takes the pickers: the picker idle the longest first, or the
one that finished the fewest tasks first, or the one that finished the most tasks first; ties in picker order or in
reverse picker order."""

from ..core_names import IDLE
from ..feature import Feature


class Pickorder(Feature):
    NAME = "pickorder"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.idle = {p: 0 for p in sim.pickers}  # tally steps in a row in which the picker was IDLE

    def picker_order(self, pickers):
        tie = 1 if self.params["ties"] == "FIRST" else -1  # ties in picker order, or in reverse picker order
        turn = self.params["turn"]
        if turn == "LONGEST":
            return sorted(pickers, key=lambda p: (-self.idle[p], tie * p.index))
        if turn == "FEWEST":
            return sorted(pickers, key=lambda p: (p.done, tie * p.index))
        return sorted(pickers, key=lambda p: (-p.done, tie * p.index))  # MOST

    def on_step(self, step):
        if step == "TALLY":
            for p in self.sim.pickers:
                self.idle[p] = self.idle[p] + 1 if p.state == IDLE else 0
