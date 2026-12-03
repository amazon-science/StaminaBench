"""Power cap: while at least `cap` CPUs hold a process, no CPU counts as idle in the dispatch step. The command POWER
sets the cap; a lower cap never makes a process leave its CPU."""

from ..feature import Feature


class Powercap(Feature):
    NAME = "powercap"
    COMMANDS = ("POWER",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.cap = params["max"]
        self.full = 0  # ticks at the end of whose dispatch step at least `cap` CPUs held a process

    def holding(self):
        """The number of CPUs that hold a process."""
        return sum(1 for proc in self.sim.running if proc is not None)

    def cpu_usable(self, cpu):
        return self.holding() < self.cap

    def command(self, name, fields):
        self.cap = int(fields["max"])
        self.sim.emit("POWER_CAP", self.cap)

    def on_step(self, step):
        if step == "DISPATCH" and self.holding() >= self.cap:
            self.full += 1

    def report(self):
        return [f"POWER {self.cap} {self.full}"]
