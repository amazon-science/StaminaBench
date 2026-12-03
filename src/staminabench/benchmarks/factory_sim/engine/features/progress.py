"""Progress: the effective priority of a job is raised by one level per `per` units of its progress, by at most `cap`
levels. Its progress is the number of its FINISH events (count OPERATIONS) or of the different stations of these
events (STATIONS). A lot of a split starts with the progress of its job; any other new job starts with none."""

from ..feature import Feature


class Progress(Feature):
    NAME = "progress"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.finished = {}  # job -> the stations of its FINISH events, in order

    def progress_of(self, job):
        stations = self.finished.get(job, [])
        return len(stations) if self.params["count"] == "OPERATIONS" else len(set(stations))

    def priority(self, job, value):
        return self.sim.raised(value, min(self.params["cap"], self.progress_of(job) // self.params["per"]))

    def on_create(self, job, parent):
        if job.parent is not None:  # a child of an S step; a replacement has no parent
            self.finished[job] = list(self.finished.get(parent, []))

    def on_leave_machine(self, job, machine, how):
        if how == "FINISH":
            self.finished.setdefault(job, []).append(machine.station)
