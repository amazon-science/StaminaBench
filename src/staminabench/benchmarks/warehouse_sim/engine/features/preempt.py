"""Preempt: at the end of the picking step, a waiting task of an open order of priority 1 preempts a busy picker
that picks a task of a less urgent open order: that task goes back to the task queue and the picker begins the
urgent one."""

from ..core_names import BUSY, OPEN, WAITING, task_name
from ..feature import Feature

VICTIMS = {"LOW": (3,), "ANY": (2, 3)}  # the priorities of the orders whose tasks can be stopped


class Preempt(Feature):
    NAME = "preempt"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.preempted = {p: 0 for p in sim.pickers}

    def on_step(self, step):
        if step != "PICKING":
            return
        sim = self.sim
        urgent = [task for task in sim.waiting_tasks() if task.order.state == OPEN and task.order.prio == 1]
        for task in urgent:
            if task.state != WAITING:  # an earlier preemption made it leave the task queue
                continue
            candidates = [p for p in sim.pickers if self.can_preempt(p, task)]
            if not candidates:
                continue
            sign = -1 if self.params["choose"] == "MOST" else 1
            picker = min(candidates, key=lambda p: (sign * p.left, p.index))
            stopped = picker.task
            sim.requeue(picker)
            self.preempted[picker] += 1
            sim.emit("PREEMPT", picker.name, task_name(task), task_name(stopped))
            sim.start(picker, task)

    def can_preempt(self, picker, task):
        if picker.state != BUSY:
            return False
        order = picker.task.order
        if order.state != OPEN or order.prio not in VICTIMS[self.params["victims"]]:
            return False
        return all(f.can_take(picker, task) and f.takes_tasks(picker) for f in self.sim.features)

    def picker_fields(self, picker):
        return [self.preempted[picker]]
