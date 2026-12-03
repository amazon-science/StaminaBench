"""Stale: a task that has waited `limit` tally steps in the task queue since it was created or last begun is dropped
in the tally step, so that its line needs its units again; by a parameter, the line never takes units from that lot
again."""

from ..core_names import task_name
from ..feature import Feature


class Stale(Feature):
    NAME = "stale"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.age = {}  # task -> tally steps in which it waited since its creation or its last PICK event
        self.avoided = {}  # line -> the lots of its stale tasks
        self.stale = 0
        self.units = 0

    def usable(self, lot, line):
        return self.params["retake"] == "ANY" or lot not in self.avoided.get(line, ())

    def on_pick(self, picker, task):
        self.age[task] = 0

    def on_step(self, step):
        if step != "TALLY":
            return
        sim = self.sim
        for task in sim.waiting_tasks():
            self.age[task] = self.age.get(task, 0) + 1
            if self.age[task] < self.params["limit"]:
                continue
            self.stale += 1
            self.units += task.units
            sim.emit("STALE", task_name(task), task.order.name, task.units)
            sim.drop_task(task)
            self.avoided.setdefault(task.line, set()).add(task.lot)

    def report(self):
        return [f"STALES {self.stale} {self.units}"]
