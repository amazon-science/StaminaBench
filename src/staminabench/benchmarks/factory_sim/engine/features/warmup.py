"""Warmup: a machine that starts a job after it has been idle for `idle` ticks or more needs a warmup of `ticks` run
steps, in which it does not process the job."""

from ..feature import Feature


class Warmup(Feature):
    NAME = "warmup"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.left_at = {}  # machine -> tick at which its last job left it; a machine that never held one has none
        self.left = {}  # machine -> run steps of warmup left
        self.count = {m: 0 for m in sim.machines}

    def needs_warmup(self, machine):
        setups = self.sim.feature("setups")
        # setups comes before warmup in the registry: its on_start has already begun the setup of this start
        if self.params["with_setup"] == "SKIP" and setups is not None and setups.in_setup(machine):
            return False
        since = self.left_at.get(machine)
        if since is None:
            return self.params["cold"] or self.sim.t >= self.params["idle"]
        return self.sim.t - since >= self.params["idle"]

    def on_start(self, job, machine):
        if not self.needs_warmup(machine):
            return
        self.sim.emit("WARMUP", machine.name)
        self.count[machine] += 1
        self.left[machine] = self.params["ticks"]

    def on_leave_machine(self, job, machine, how):
        self.left_at[machine] = self.sim.t
        self.left.pop(machine, None)

    def skips_tick(self, job, machine):
        """Asked in registry order after setups: a warmup tick happens in a run step in which no feature before
        warmup, such as a setup, skipped the tick."""
        if self.left.get(machine, 0) == 0:
            return False
        self.left[machine] -= 1
        return True

    def report(self):
        return [f"WARMUPS {m.name} {self.count[m]}" for m in self.sim.machines]
