"""Priority ceilings: every mutex has a ceiling, a priority, and a process that holds mutexes gets the most urgent of
its effective priority by the rules before and the ceilings of the mutexes it holds."""

from ..feature import Feature


class Ceiling(Feature):
    NAME = "ceiling"

    def priority(self, proc, value):
        for m in self.sim.feature("mutex").held_by(proc):
            value = self.sim.more_urgent(value, self.params["ceilings"][m - 1])
        return value
