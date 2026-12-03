"""Sleeping: the instruction S<n> blocks for n ticks, or until the next multiple of n."""

from ..feature import Feature


class Sleep(Feature):
    NAME = "sleep"
    INSTRUCTIONS = ("S",)

    def instruction(self, proc, op, n):
        t = self.sim.t
        end = t + n if self.params["mode"] == "FOR" else (t // n + 1) * n
        self.sim.block_until(proc, "SLEEP", end)
        return True
