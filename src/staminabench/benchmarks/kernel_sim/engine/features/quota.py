"""CPU quotas: the processes of a group share a budget of CPU ticks per period; when it is used up, they block
until the next period."""

from ..core_names import READY, RUNNING
from ..feature import Feature

GROUPS = 2


class Quota(Feature):
    NAME = "quota"
    SPAWN_KEYS = ("group",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.group = {}  # proc -> its group
        self.use = {g: 0 for g in range(1, GROUPS + 1)}  # CPU ticks in the current period
        self.cpu = {g: 0 for g in range(1, GROUPS + 1)}  # CPU ticks over the whole run
        self.throttles = {g: 0 for g in range(1, GROUPS + 1)}

    def on_spawn(self, proc, fields):
        if "group" in fields:
            self.group[proc] = int(fields["group"])

    def on_create(self, proc, parent):
        if parent in self.group:
            self.group[proc] = self.group[parent]

    def used_up(self, proc):
        g = self.group.get(proc)
        return g is not None and self.use[g] >= self.params["budgets"][g - 1]

    def ran(self, proc, cpu):
        g = self.group.get(proc)
        if g is not None:
            self.use[g] += 1
            self.cpu[g] += 1

    def on_step(self, step):
        if step == "START" and self.sim.t % self.params["period"] == 0:
            self.use = {g: 0 for g in self.use}
        if step == ("COMMANDS" if self.sim.spec["wake_first"] else "WAKE"):
            self.throttle()

    def throttle(self):
        """Right before the dispatch step: the running, then the ready processes of used-up groups block."""
        running = [p for p in self.sim.running if p is not None and self.used_up(p)]
        ready = [p for p in self.sim.ready if self.used_up(p)]
        period = self.params["period"]
        for proc in running + ready:
            assert proc.state in (RUNNING, READY)
            self.throttles[self.group[proc]] += 1
            self.sim.block_until(proc, "QUOTA", (self.sim.t // period + 1) * period)

    def report(self):
        return [f"GROUP {g} {self.cpu[g]} {self.throttles[g]}" for g in self.use]
