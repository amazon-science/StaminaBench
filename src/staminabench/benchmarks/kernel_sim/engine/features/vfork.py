"""Blocking fork: the process whose F instruction created a child blocks until the child terminates, or until the
child ends its first C instruction."""

from ..core_names import READY, TERMINATED
from ..feature import Feature

VFORK = "VFORK"


class Vfork(Feature):
    NAME = "vfork"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.parent_of = {}  # child -> the parent that waits for it, in the order in which the parents blocked
        self.done = set()  # children that ended their first C instruction while their parent waits

    def on_fork(self, parent, child):
        if child.state != READY:  # held or waiting for memory: the parent goes on
            return
        self.sim.block(parent, VFORK)
        self.parent_of[child] = parent

    def end_wait(self, child):
        parent = self.parent_of.pop(child)
        self.done.discard(child)
        if parent.state not in TERMINATED:  # a parent whose own clean-up is not over yet only loses its wait
            self.sim.wake(parent)

    def on_step(self, step):
        if step == "RUN" and self.params["until"] == "FIRST":
            # After the whole run step, so that every feature that runs ticks of C instructions (speed) has run them.
            self.done.update(c for c in self.parent_of if c.pc == 0 and c.left == 0)
        if step == "WAKE":
            for child in [c for c in self.parent_of if c in self.done]:
                if child in self.parent_of:  # a wakeup before it can have ended this wait by a termination
                    self.end_wait(child)

    def on_terminate(self, proc):
        for child in [c for c, parent in self.parent_of.items() if parent is proc]:  # a waiting parent terminated
            self.end_wait(child)
        if proc in self.parent_of:
            self.end_wait(proc)
