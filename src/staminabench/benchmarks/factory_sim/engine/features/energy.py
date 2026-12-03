"""Energy: a power limit on the machines that draw power. In the dispatch step, while at least `limit` machines draw
power, an idle machine that does not draw power does not count as idle. A machine draws power while it holds a job
(by `setup_draws`, also while it is in a setup) and, with `release` TICK, until the end of the tick in which a job
left it."""

from ..feature import Feature


class Energy(Feature):
    NAME = "energy"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.left_at = {}  # machine -> tick at which a job last left it
        self.peak = 0  # the most machines that drew power at the end of a dispatch step
        self.full = 0  # ticks at the end of whose dispatch step at least `limit` machines drew power

    def in_setup(self, machine):
        setups = self.sim.feature("setups")
        return setups is not None and setups.in_setup(machine)

    def draws(self, machine):
        if machine.job is not None and (self.params["setup_draws"] or not self.in_setup(machine)):
            return True
        return self.params["release"] == "TICK" and self.left_at.get(machine) == self.sim.t

    def drawing(self):
        return sum(1 for m in self.sim.machines if self.draws(m))

    def machine_usable(self, machine):
        return self.draws(machine) or self.drawing() < self.params["limit"]

    def on_leave_machine(self, job, machine, how):
        self.left_at[machine] = self.sim.t

    def on_step(self, step):
        if step != "DISPATCH":
            return
        n = self.drawing()
        self.peak = max(self.peak, n)
        if n >= self.params["limit"]:
            self.full += 1

    def report(self):
        return [f"ENERGY {self.peak} {self.full}"]
