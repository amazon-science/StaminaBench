"""Shifts: the last `brk` ticks of every period of `period` ticks are a break, in which no job starts and, by a
parameter, the jobs on machines are not processed."""

from ..feature import Feature


class Shifts(Feature):
    NAME = "shifts"

    def in_break(self, t):
        period = self.params["period"]
        return t % period >= period - self.params["brk"]

    def on_step(self, step):
        t = self.sim.t
        if step != "START" or t == 0:
            return
        if self.in_break(t) and not self.in_break(t - 1):
            self.sim.emit("BREAK_START")
        elif self.in_break(t - 1) and not self.in_break(t):
            self.sim.emit("BREAK_END")

    def machine_usable(self, machine):
        return not self.in_break(self.sim.t)

    def may_preempt(self, first, victim):
        return not self.in_break(self.sim.t)

    def skips_tick(self, job, machine):
        """A setup tick comes first (setups is before shifts in registry order), so a setup goes on in a break."""
        return self.params["mode"] == "STOP" and self.in_break(self.sim.t)
