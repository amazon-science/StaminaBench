"""Context switches: a dispatch can cost switch ticks, in which the process holds its CPU but does not run."""

from ..feature import Feature


class Switchcost(Feature):
    NAME = "switchcost"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.last = {}  # cpu -> the process dispatched last on it
        self.left = {}  # proc -> ticks left of its switch
        self.spent = {}  # proc -> ticks it spent in switches

    def on_dispatch(self, proc, cpu):
        ticks = 0
        if self.last.get(cpu, proc) is not proc:
            ticks += self.params["cost"]
        if proc.last_cpu is not None and proc.last_cpu != cpu:
            ticks += self.params["migrate"]
        self.last[cpu] = proc
        self.left[proc] = ticks
        if ticks:
            self.sim.emit("SWITCH", proc.name, ticks)

    def on_leave_cpu(self, proc, how):
        self.left[proc] = 0

    def skips_tick(self, proc, cpu):
        return self.left.get(proc, 0) > 0

    def on_step(self, step):
        if step != "RUN":
            return
        for proc in self.sim.running:
            if proc is not None and self.left.get(proc, 0) > 0:
                self.left[proc] -= 1
                self.spent[proc] = self.spent.get(proc, 0) + 1

    def proc_fields(self, proc):
        return (self.spent.get(proc, 0),)
