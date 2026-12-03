"""Wake boost: a process that wakes has its effective priority raised until it has run some ticks or blocks again."""

from ..feature import Feature


class Wakeboost(Feature):
    NAME = "wakeboost"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.left = {}  # proc -> ticks of running left in its boost
        self.ran_now = []  # the boosted processes that ran in the current run step

    def priority(self, proc, value):
        return self.sim.raised(value, self.params["levels"]) if proc in self.left else value

    def on_wake(self, proc):
        self.left[proc] = self.params["ticks"]

    def ran(self, proc, cpu):
        if proc in self.left:
            self.ran_now.append(proc)

    def on_step(self, step):
        if step != "RUN":
            return
        for proc in self.ran_now:
            self.left[proc] -= 1
            if self.left[proc] == 0:
                del self.left[proc]
        self.ran_now = []

    def on_block(self, proc):
        self.left.pop(proc, None)

    def on_terminate(self, proc):
        self.left.pop(proc, None)
