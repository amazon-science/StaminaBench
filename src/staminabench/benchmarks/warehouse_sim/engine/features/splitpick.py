"""Splitpick: a take of more than `max` units is split into several tasks, its pieces; by a parameter, the picked
units of the pieces of one split ship only once no piece of it waits or is being picked."""

from ..core_names import DONE, PICKING, WAITING
from ..feature import Feature


def pieces(units, top, mode):
    """The units of the pieces of a take of `units` units, in order."""
    n = -(-units // top)
    if mode == "FULL":
        return [top] * (n - 1) + [units - (n - 1) * top]
    return [units // n + 1] * (units % n) + [units // n] * (n - units % n)  # EVEN


class Splitpick(Feature):
    NAME = "splitpick"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.splits = []  # the pieces of each split take, in order
        self.to_come = 0  # the pieces of the last split that new_task has not created yet

    def task_parts(self, line, lot, parts):
        assert len(parts) == 1, "splitpick expects a single part"
        if parts[0] <= self.params["max"]:
            return parts
        parts = pieces(parts[0], self.params["max"], self.params["mode"])
        self.splits.append([])
        self.to_come = len(parts)
        return parts

    def on_alloc(self, task):
        if self.to_come > 0:
            self.splits[-1].append(task)
            self.to_come -= 1

    def picked_units(self, task):
        """The units of a finished piece that are picked units of its line: none when a recall scrapped them."""
        recall = self.sim.feature("recall")
        return 0 if recall is not None and task in recall.scrapped_tasks else task.units

    def ship_units(self, order, units):
        if self.params["ship"] == "APART":
            return units
        held = {}
        for split in self.splits:
            if split[0].order is order and any(t.state in (WAITING, PICKING) for t in split):
                line = split[0].line
                held[line] = held.get(line, 0) + sum(self.picked_units(t) for t in split if t.state == DONE)
        units = {line: min(k, line.picked - held.get(line, 0)) for line, k in units.items()}
        return {line: k for line, k in units.items() if k > 0}

    def report(self):
        return [f"SPLIT {len(self.splits)} {sum(len(split) for split in self.splits)}"]
