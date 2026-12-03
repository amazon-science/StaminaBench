"""Backlog: at the end of every tally step the task queue is measured (its tasks, or their units); a backlog begins
when the size reaches `limit` (BACKLOG) and ends when it is below the limit again, or when the queue is empty
(BACKLOG_END). A report line counts the backlogs and gives the largest size."""

from ..core_names import IDLE
from ..feature import Feature


class Backlog(Feature):
    NAME = "backlog"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.since = None  # the tick of the tally step at which the backlog that is going on began
        self.backlogs = 0
        self.ticks = 0  # tally steps that belong to a backlog
        self.largest = 0
        self.first = None  # the first tick at whose tally step the queue had the largest size

    def on_step(self, step):
        if step != "TALLY":
            return
        sim = self.sim
        tasks = sim.waiting_tasks()
        units = sum(task.units for task in tasks)
        size = len(tasks) if self.params["count"] == "TASKS" else units
        if self.first is None or size > self.largest:
            self.largest, self.first = size, sim.t
        if self.since is None and size >= self.params["limit"]:
            self.since = sim.t
            self.backlogs += 1
            sim.emit("BACKLOG", len(tasks), units, sum(p.state == IDLE for p in sim.pickers))
        elif self.since is not None and (size < self.params["limit"] if self.params["end"] == "BELOW" else size == 0):
            sim.emit("BACKLOG_END", sim.t - self.since)
            self.since = None
        if self.since is not None:
            self.ticks += 1

    def report(self):
        return [f"BACKLOGS {self.backlogs} {self.ticks} {self.largest} {'-' if self.first is None else self.first}"]
