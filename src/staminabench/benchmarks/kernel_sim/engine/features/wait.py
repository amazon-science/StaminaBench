"""Waiting for children: the instruction W blocks until the children, or all descendants, of the process have
terminated, all of them or any one of them."""

from ..core_names import TERMINATED
from ..feature import Feature


class Wait(Feature):
    NAME = "wait"
    INSTRUCTIONS = ("W",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.waiting = []  # processes blocked on a W instruction

    def ancestors(self, proc):
        """The processes whose W instructions wait for `proc`, nearest first: its parent, and with the scope
        DESCENDANTS also the parent of its parent, and so on."""
        out = []
        anc = proc.parent
        while anc is not None:
            out.append(anc)
            if self.params["scope"] == "CHILDREN":
                break
            anc = anc.parent
        return out

    def has_live(self, proc):
        """Whether a process that a W instruction of `proc` waits for has not terminated."""
        return any(p.state not in TERMINATED and proc in self.ancestors(p) for p in self.sim.procs)

    def instruction(self, proc, op, arg):
        if not self.has_live(proc):
            return False
        self.sim.block(proc, "WAIT")
        self.waiting.append(proc)
        return True

    def on_terminate(self, proc):
        if proc in self.waiting:
            self.waiting.remove(proc)
        for anc in self.ancestors(proc):
            if anc.state in TERMINATED:  # its own clean-up, which takes it out of the wait, is not over yet
                continue
            if anc in self.waiting and (self.params["wait_for"] == "ANY" or not self.has_live(anc)):
                self.waiting.remove(anc)
                self.sim.wake(anc)
