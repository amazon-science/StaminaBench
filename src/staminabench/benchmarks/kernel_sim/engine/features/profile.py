"""Profile: every `period` ticks, at the end of the run step, a sample names the process that ran on each CPU, and the
report gives the number of samples that named each process."""

from ..feature import Feature


class Profile(Feature):
    NAME = "profile"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.ran_on = {}  # cpu -> the process that ran on it in the current run step
        self.samples = {}  # proc -> number of samples that named it

    def ran(self, proc, cpu):
        self.ran_on[cpu] = proc

    def on_step(self, step):
        if step != "RUN":
            return
        if self.sim.t % self.params["period"] == 0:
            names = []
            for cpu in range(self.sim.ncpus):
                proc = self.ran_on.get(cpu)
                if proc is not None:
                    self.samples[proc] = self.samples.get(proc, 0) + 1
                names.append("-" if proc is None else proc.name)
            self.sim.emit("SAMPLE", *names)
        self.ran_on = {}

    def report(self):
        procs = self.sim.procs
        if self.params["order"] == "SAMPLES":
            procs = sorted(procs, key=lambda p: -self.samples.get(p, 0))  # stable: creation order among ties
        return [f"PROFILE {p.name} {self.samples.get(p, 0)}" for p in procs]
