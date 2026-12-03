"""Credits and the policy CREDIT: every process gets a grant of credits by the band of its effective priority when it
is created and at every refill, up to a cap, and pays 1 credit per tick it runs. The policy puts the processes with
more than 0 credits first, has the core's time slices, and a process that wakes with credits enters the ready queue
at its head."""

from ..feature import Feature
from .slices import band


class Credit(Feature):
    NAME = "credit"
    POLICIES = ("CREDIT",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.credits = {}  # proc -> credits, under every policy

    def grant(self, proc):
        return self.params["grants"][band(self.sim, proc)]

    def on_create(self, proc, parent):
        self.credits[proc] = min(self.params["cap"], self.grant(proc))

    def on_step(self, step):
        t = self.sim.t
        if step == "START" and t > 0 and t % self.params["period"] == 0:
            for proc in self.sim.live():
                self.credits[proc] = min(self.params["cap"], self.credits[proc] + self.grant(proc))

    def ran(self, proc, cpu):
        self.credits[proc] -= 1

    def on_enter_ready(self, proc, how):
        if (how == "WAKE" and self.sim.spec["policy"] == "CREDIT" and self.params["wake_head"]
                and self.credits[proc] > 0):
            self.sim.ready.remove(proc)
            self.sim.ready.insert(0, proc)

    def order(self, ready):
        return sorted(ready, key=lambda p: self.credits[p] <= 0)  # stable: queue order in each group

    def slice_of(self, proc):
        return self.sim.spec["slice"]

    def proc_fields(self, proc):
        return (self.credits[proc],)
