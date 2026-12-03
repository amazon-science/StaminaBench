"""CPU speeds: a process that runs a tick on a CPU of speed s runs up to s ticks of its current C instruction, while
its CPU time and its time slice grow by 1."""

from ..feature import Feature


class Speed(Feature):
    NAME = "speed"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.work = [0] * sim.ncpus  # cpu -> ticks of C instructions run on it

    def ran(self, proc, cpu):
        """The core ran 1 tick of the C instruction (unless the process stalled); a faster CPU runs more."""
        if any(f.stalls(proc, cpu) for f in self.sim.features):
            return
        more = min(self.params["speeds"][cpu] - 1, proc.left)
        proc.left -= more
        self.work[cpu] += 1 + more

    def report(self):
        return [f"SPEED {cpu} {self.params['speeds'][cpu]} {self.work[cpu]}" for cpu in range(self.sim.ncpus)]
