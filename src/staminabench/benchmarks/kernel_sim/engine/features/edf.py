"""Deadlines: SPAWN key deadline makes a real-time process. Real-time processes come first in policy order, by
earliest deadline, preempt other processes under every policy, and miss their deadline with an event and an
action."""

from ..core_names import KILLED, TERMINATED
from ..feature import Feature


class Edf(Feature):
    NAME = "edf"
    SPAWN_KEYS = ("deadline",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.deadline = {}  # proc -> deadline, for the real-time processes

    def on_spawn(self, proc, fields):
        if "deadline" in fields:
            self.deadline[proc] = int(fields["deadline"])

    def on_create(self, proc, parent):
        if parent in self.deadline:
            self.deadline[proc] = self.deadline[parent]

    def reorder(self, procs):
        real = sorted((p for p in procs if p in self.deadline), key=lambda p: self.deadline[p])  # stable
        return real + [p for p in procs if p not in self.deadline]

    def may_preempt(self, first, victim):
        if victim not in self.deadline:
            return True
        return first in self.deadline and self.deadline[first] < self.deadline[victim]

    def preempt_victim(self, first, running):
        if first not in self.deadline:
            return None
        normal = [p for p in running if p not in self.deadline]
        if normal:
            return min(normal, key=lambda p: (self.sim.rank(p), -p.cpu))
        return max(running, key=lambda p: (self.deadline[p], p.cpu))

    def on_step(self, step):
        if step != "COMPLETION":
            return
        for proc in list(self.sim.procs):
            if self.deadline.get(proc) != self.sim.t or proc.state in TERMINATED:
                continue
            self.sim.emit("MISS", proc.name)
            if self.params["miss"] == "KILL":
                self.sim.terminate(proc, KILLED)
            else:
                del self.deadline[proc]
