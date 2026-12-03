"""Cure boost: a job that wakes at the end of a cure (waits CURE) or of any wait (ALL) is boosted, which raises its
effective priority by `levels` levels, until its next START (until START) or right after its next FINISH (FINISH)."""

from ..feature import Feature


class Cureboost(Feature):
    NAME = "cureboost"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.boosted = set()
        # The jobs whose cure ends at the current tick: their last WAIT had the reason CURE, so their wait is a timer
        # with that reason. A cure lasts at least 1 tick, so no such timer comes during the tick.
        self.curing = set()

    def priority(self, job, value):
        return self.sim.raised(value, self.params["levels"]) if job in self.boosted else value

    def on_step(self, step):
        if step == "START":
            self.curing = {timer[2] for timer in self.sim.timers if timer[0] == self.sim.t and timer[3] == "CURE"}

    def on_wait(self, job):
        self.curing.discard(job)  # a new wait: one whose cure ended without a wakeup (it was held) and went on

    def on_wake(self, job):
        if self.params["waits"] == "ALL" or job in self.curing:
            self.boosted.add(job)
        self.curing.discard(job)

    def on_start(self, job, machine):
        if self.params["until"] == "START":
            self.boosted.discard(job)

    def on_leave_machine(self, job, machine, how):
        if self.params["until"] == "FINISH" and how == "FINISH":
            self.boosted.discard(job)

    def on_terminate(self, job):
        self.boosted.discard(job)
