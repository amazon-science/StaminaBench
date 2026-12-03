"""Joining: at the step J the lots of a split wait for each other; then one lot goes on and the others merge into it.
Every lot keeps a list of its open splits, and a J step is for the last one. A lot that other lots wait for is late,
and its effective priority can be raised (parameter `late`)."""

from ..core_names import MAX_PRIO, MERGED, MIN_PRIO, TERMINATED
from ..feature import Feature


class Lots:
    """The lots of one split, in creation order (the job that split first), and those that wait at J for it."""

    def __init__(self, job, children):
        self.lots = [job] + children
        self.waiting = []


class Join(Feature):
    NAME = "join"
    STEPS = ("J",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.open = {}  # job -> its open splits, in the order in which it took part in them

    def on_split(self, job, children):
        split = Lots(job, children)
        self.open.setdefault(job, []).append(split)
        for child in children:
            self.open[child] = [split]

    def live(self, split):
        return [j for j in split.lots if j.state not in TERMINATED]

    def ready(self, split, job=None):
        """Whether every live lot of `split` other than `job` waits at J for it."""
        return all(j in split.waiting for j in self.live(split) if j is not job)

    def step(self, job, op, arg):
        splits = self.open.get(job)
        if not splits:
            return False
        split = splits[-1]
        if self.ready(split, job):
            self.join(split)
            return job.state in TERMINATED
        split.waiting.append(job)
        self.sim.wait(job, "JOIN")
        return True

    def join(self, split):
        for lot in split.lots:
            if split in self.open.get(lot, ()):
                self.open[lot].remove(split)
        keeper, *merged = self.live(split)
        for f in self.sim.features:
            f.on_join(keeper, merged)
        for lot in merged:
            if lot.state not in TERMINATED:
                self.sim.terminate(lot, MERGED)
        if keeper in split.waiting and keeper.state not in TERMINATED:
            self.sim.wake(keeper)

    def on_terminate(self, job):
        splits = self.open.get(job, [])
        for split in splits:
            if job in split.waiting:
                split.waiting.remove(job)
        for split in reversed(list(splits)):
            if split in self.open.get(job, ()) and self.live(split) and self.ready(split):
                self.join(split)

    def late(self, job):
        """Whether a split of `job` has a lot that waits at J for it, and `job` does not. A terminated lot waits at J
        for no split, also in its clean-up before it leaves `waiting`."""
        return any(job not in s.waiting and any(j.state not in TERMINATED for j in s.waiting)
                   for s in self.open.get(job, ()))

    def priority(self, job, value):
        if self.params["late"] == "NONE" or job.state in TERMINATED or not self.late(job):
            return value
        return self.sim.raised(value, 1 if self.params["late"] == "RAISE" else MAX_PRIO - MIN_PRIO)
