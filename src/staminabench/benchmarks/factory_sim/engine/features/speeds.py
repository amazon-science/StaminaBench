"""Speeds: the fast machines take `rate` ticks off the ticks left of their job in each run step in which they process
it, while its work time and their busy time grow by 1."""

from ..feature import Feature

FAST_NUMBERS = {"FIRST": 1, "SECOND": 2}


class Speeds(Feature):
    NAME = "speeds"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.done = {m: 0 for m in sim.machines}  # machine -> ticks of operations it processed

    def fast(self, machine):
        if self.params["fast"] == "LAST":
            return machine.number == len(self.sim.station_machines(machine.station))
        return machine.number == FAST_NUMBERS[self.params["fast"]]

    def speed(self, machine):
        return self.params["rate"] if self.fast(machine) else 1

    def ran(self, job, machine):
        """The core took 1 tick off, unless a feature stalled the job; a fast machine takes the rest of its rate."""
        if any(f.stalls(job, machine) for f in self.sim.features):
            return
        more = min(self.speed(machine) - 1, job.left)
        job.left -= more
        self.done[machine] += 1 + more

    def report(self):
        return [f"SPEED {m.name} {self.speed(m)} {self.done[m]}" for m in self.sim.machines]
