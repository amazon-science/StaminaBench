"""Orphans: when a process terminates, its live children are killed, depth first, or get its parent as their parent."""

from ..core_names import KILLED, TERMINATED
from ..feature import Feature


class Orphans(Feature):
    NAME = "orphans"

    def on_terminate(self, proc):
        for child in [p for p in self.sim.procs if p.parent is proc]:  # creation order
            if child.state in TERMINATED:  # also a child that something earlier in the clean-up terminated
                continue
            if self.params["mode"] == "KILL":
                self.sim.terminate(child, KILLED)
            else:
                child.parent = proc.parent
                self.sim.emit("REPARENT", child.name, "-" if proc.parent is None else proc.parent.name)
