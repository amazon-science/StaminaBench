"""Priority decay: the ticks that a process has run since it last blocked or was created, its decay count, lower its
effective priority. The count grows after the run step, like a wake boost, so that the run step sees the count of the
start of the tick."""

from ..feature import Feature


class Decay(Feature):
    NAME = "decay"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {}  # proc -> its decay count
        self.ran_now = []  # the processes that ran in the current run step

    def priority(self, proc, value):
        levels = min(self.params["max"], self.count.get(proc, 0) // self.params["every"])
        return self.sim.lowered(value, levels)

    def ran(self, proc, cpu):
        self.ran_now.append(proc)

    def on_step(self, step):
        if step != "RUN":
            return
        for proc in self.ran_now:
            self.count[proc] = self.count.get(proc, 0) + 1
        self.ran_now = []

    def on_block(self, proc):
        self.count[proc] = 0
