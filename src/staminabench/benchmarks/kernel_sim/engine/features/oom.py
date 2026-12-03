"""Out of memory: when the first process of the memory queue has waited `limit` ticks, a process that holds a block
is killed at the start of the tick, and again while the rule applies."""

from ..core_names import KILLED
from ..feature import Feature


class Oom(Feature):
    NAME = "oom"

    def on_step(self, step):
        if step != "START":
            return
        memory = self.sim.feature("memory")
        while memory.queue and self.sim.t - memory.since[memory.queue[0]] >= self.params["limit"]:
            holders = [p for p in self.sim.procs if p in memory.held]
            if not holders:
                return
            if self.params["victim"] == "LARGEST":
                victim = max(holders, key=lambda p: (memory.held[p][1], p.order))
            else:
                victim = max(holders, key=lambda p: p.order)
            self.sim.emit("OOM", victim.name)
            self.sim.terminate(victim, KILLED)
