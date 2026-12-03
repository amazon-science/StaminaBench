"""WIP log: at every tick that is a multiple of `period`, right before the dispatch step or at the end of the run step,
an event with the number of jobs in each state that is not terminal and the number of terminated jobs; by `repeat`
CHANGED, only when a count changed since the last such line."""

from ..core_names import BUSY, QUEUED, TERMINATED, WAITING
from ..feature import Feature

# The states that the line counts, in order, with the feature that adds each one (None for the core).
STATES = ((QUEUED, None), (BUSY, None), (WAITING, None), ("HELD", "hold"), ("BLOCKED", "buffers"),
          ("DEFERRED", "cadence"), ("WAITLISTED", "conwip"))


class Wiplog(Feature):
    NAME = "wiplog"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.states = [s for s, owner in STATES if owner is None or owner in sim.spec["features"]]
        self.last = None  # the counts of the last WIP line

    def point(self):
        if self.params["point"] == "RUN":
            return "RUN"
        return "COMMANDS" if self.sim.spec["wake_first"] else "WAKE"  # the later of the two steps before dispatch

    def on_step(self, step):
        if step != self.point() or self.sim.t % self.params["period"]:
            return
        counts = {s: 0 for s in self.states}
        ended = 0
        for job in self.sim.jobs:
            if job.state in TERMINATED:
                ended += 1
            else:
                counts[job.state] += 1  # a state the line does not know raises
        values = [counts[s] for s in self.states] + [ended]
        if self.params["repeat"] == "CHANGED" and values == self.last:
            return
        self.last = values
        self.sim.emit("WIP", *values)
