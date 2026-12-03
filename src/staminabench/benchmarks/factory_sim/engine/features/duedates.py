"""Due dates: the release key `due`, which lots of a split take over from their job, the rule EDD (earliest due date
first, jobs without one last; by `ties` URGENT the more urgent first among equal due dates; with `preempt` the first
queued job preempts the job with the latest due date on a machine when its own is earlier), and the tardiness of
every terminated job with a due date."""

from ..feature import Feature

NONE = (1, 0)  # the key of a job without a due date: after every due date


class Duedates(Feature):
    NAME = "duedates"
    RELEASE_KEYS = ("due",)
    RULES = ("EDD",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.due = {}  # job -> its due date

    def due_of(self, job):
        """The due date of `job`, or None when it has none."""
        return self.due.get(job)

    def key(self, job):
        due = self.due.get(job)
        return NONE if due is None else (0, due)

    def on_release(self, job, fields):
        if "due" in fields:
            self.due[job] = int(fields["due"])

    def on_create(self, job, parent):
        if job.parent is not None and parent in self.due:  # a child of an S step; a replacement has no parent
            self.due[job] = self.due[parent]

    def order(self, queue, station):
        if self.params["ties"] == "URGENT":
            return self.sim.ranked(queue, lambda j: (self.key(j), -self.sim.rank(j)))
        return self.sim.ranked(queue, self.key)

    def victim(self, first, busy):
        if not self.params["preempt"]:
            return None
        latest = max(busy, key=lambda j: (self.key(j), j.machine.index))
        return latest if self.key(first) < self.key(latest) else None

    def job_fields(self, job):
        due = self.due.get(job)
        if due is None or job.finish is None:
            return ("-",)
        return (max(0, job.finish - due),)
