"""Orphans: when a job terminates, its live children are cancelled, depth first, or get its parent as their parent
(none when it has none), or lose their parent."""

from ..core_names import CANCELLED, TERMINATED
from ..feature import Feature


class Orphans(Feature):
    NAME = "orphans"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.parent = {}  # job -> its parent, or None; only the children of S steps have one

    def on_split(self, job, children):
        for child in children:
            self.parent[child] = job

    def on_terminate(self, job):
        children = [j for j in self.sim.jobs if self.parent.get(j) is job]  # creation order
        new = self.parent.get(job)
        for child in children:
            if child.state in TERMINATED:  # also a child that something earlier in the clean-up terminated
                continue
            if self.params["mode"] == "CANCEL":
                self.sim.terminate(child, CANCELLED)
            elif self.params["mode"] == "ADOPT":
                self.parent[child] = new
                self.sim.emit("ADOPT", child.name, "-" if new is None else new.name)
            else:
                self.parent[child] = None
                self.sim.emit("ORPHAN", child.name)

    def job_fields(self, job):
        parent = self.parent.get(job)
        return ("-" if parent is None else parent.name,)
