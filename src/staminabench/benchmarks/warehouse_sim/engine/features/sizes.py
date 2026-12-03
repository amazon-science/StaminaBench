"""Sizes: the pick ticks of a task depend on its units."""

from ..feature import Feature


class Sizes(Feature):
    NAME = "sizes"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.extra = {p: 0 for p in sim.pickers}  # ticks that the rule added to the tasks the picker began

    def sized(self, units):
        base, per = self.sim.spec["pick_ticks"], self.params["per"]
        if self.params["mode"] == "STEP":
            return base + (units - 1) // per
        return base if units <= per else 2 * base

    def pick_ticks(self, picker, task, ticks):
        batching = self.sim.feature("batching")
        units = batching.units(picker, task) if batching is not None else task.units
        more = self.sized(units) - self.sim.spec["pick_ticks"]
        self.extra[picker] += more
        return ticks + more

    def picker_fields(self, picker):
        return [self.extra[picker]]
