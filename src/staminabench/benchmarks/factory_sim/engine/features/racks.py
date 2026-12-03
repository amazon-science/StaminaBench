"""Curing racks: a W step cures only on a slot of the rack. A job that finds no free slot waits for one, or, by a
parameter, cures without one for twice as long. The slot is free again when the cure ends."""

from ..feature import Feature


class Racks(Feature):
    NAME = "racks"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.free = params["slots"]
        self.waiting = []  # (job, ticks of its W step) of the jobs that wait for a slot, in queue order
        self.holders = set()  # the jobs that cure on a slot
        self.shortages = 0  # W steps taken while no slot was free

    def cure(self, job, ticks):
        if self.free > 0:
            self.free -= 1
            self.start_cure(job, ticks)
            return True
        self.shortages += 1
        if self.params["full"] == "FLOOR":
            self.sim.wait_until(job, "CURE", self.sim.t + 2 * ticks)
        else:
            self.waiting.append((job, ticks))
            self.sim.wait(job, "RACK")
        return True

    def start_cure(self, job, ticks):
        self.holders.add(job)
        self.sim.wait_until(job, "CURE", self.sim.t + ticks)

    def next_waiting(self):
        if self.params["order"] == "FIFO":
            return self.waiting[0]
        return sorted(self.waiting, key=lambda entry: -self.sim.rank(entry[0]))[0]

    def free_slot(self, job):
        """`job` gives its slot back: the slot passes to the next waiting job, whose cure starts, or becomes free."""
        self.holders.discard(job)
        if not self.waiting:
            self.free += 1
            return
        entry = self.next_waiting()
        self.waiting.remove(entry)
        self.start_cure(*entry)

    def wake_instead(self, job):
        """The cure of a job on a slot ends: the slot is free again before the job wakes."""
        if job in self.holders:
            self.free_slot(job)
        return False

    def on_terminate(self, job):
        self.waiting = [entry for entry in self.waiting if entry[0] is not job]
        if job in self.holders:
            self.free_slot(job)

    def report(self):
        return [f"RACKS {self.free} {self.shortages}"]
