"""Task log: at the end, a TASK line per task with its order, lot, units and state, the ticks of its ALLOC event, its
first PICK event and its end (finished or dropped), the picker of its last PICK event and its number of PICK events;
as ticks or as ticks since its creation, in task number order or by order."""

from ..core_names import DONE, DROPPED, PICKING, WAITING, lot_name, task_name
from ..feature import Feature

STATES = {WAITING: "WAITING", PICKING: "PICKING", DONE: "PICKED", DROPPED: "DROPPED"}


class Tasklog(Feature):
    NAME = "tasklog"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.created = {}  # task -> the tick of its ALLOC event
        self.began = {}  # task -> the tick of its first PICK event
        self.picker = {}  # task -> the picker of its last PICK event
        self.picks = {}  # task -> its PICK events
        self.ended = {}  # task -> the tick at which it was finished or dropped

    def on_alloc(self, task):
        self.created[task] = self.sim.t

    def on_pick(self, picker, task):
        self.began.setdefault(task, self.sim.t)
        self.picker[task] = picker
        self.picks[task] = self.picks.get(task, 0) + 1

    def on_task_picked(self, task):
        self.ended[task] = self.sim.t

    def on_drop(self, task, was):
        self.ended[task] = self.sim.t

    def line(self, task):
        base = self.created[task] if self.params["times"] == "SPAN" else 0

        def tick(t):
            return "-" if t is None else str(t - base)
        picker = self.picker.get(task)
        fields = [task_name(task), task.order.name, lot_name(task.lot), str(task.units), STATES[task.state],
                  str(self.created[task]), tick(self.began.get(task)), tick(self.ended.get(task)),
                  "-" if picker is None else picker.name, str(self.picks.get(task, 0))]
        return "TASK " + " ".join(fields)

    def report(self):
        tasks = list(self.sim.tasks)
        if self.params["order"] == "ORDER":
            tasks.sort(key=lambda task: (task.order.number, task.number))
        return [self.line(task) for task in tasks]
