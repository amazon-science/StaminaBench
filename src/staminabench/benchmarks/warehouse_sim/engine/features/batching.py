"""Batching: a picker that begins a task also takes the other waiting tasks of the same lot (or order) that fit in
its batch, and finishes them all together."""

from ..core_names import PICKING, WAITING, task_name
from ..feature import Feature


class Batching(Feature):
    NAME = "batching"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.batch = {}  # busy picker with a batch of 2 tasks or more -> its tasks, the first task first
        self.joined = {p: 0 for p in sim.pickers}

    def same(self, a, b):
        return a.lot is b.lot if self.params["by"] == "LOT" else a.order is b.order

    def units(self, picker, task):
        """The units of the batch that `picker` begins with `task`."""
        return sum(t.units for t in self.batch.get(picker, [task]))

    def pick_ticks(self, picker, task, ticks):
        """`picker` begins `task`: the batch is formed here, so that the rules after it see its units."""
        sim = self.sim
        tasks = [task]
        units = task.units
        for other in sorted(sim.waiting_tasks(), key=sim.core_task_key):
            if (self.same(other, task) and units + other.units <= self.params["max"]
                    and all(f.can_take(picker, other) for f in sim.features)):
                tasks.append(other)
                units += other.units
        if len(tasks) == 1:
            return ticks
        self.batch[picker] = tasks
        return ticks + (len(tasks) - 1 if self.params["extra"] == "TICK" else 0)

    def on_pick(self, picker, task):
        tasks = self.batch.get(picker)
        if tasks is None or task is not tasks[0]:
            return
        for other in tasks[1:]:
            other.state = PICKING
            other.picker = picker
            self.joined[picker] += 1
            self.sim.emit("PICK", picker.name, task_name(other))
            for f in self.sim.features:
                f.on_pick(picker, other)

    def completion_instead(self, picker):
        """The picker finishes its batch: every task but the last (by number) here, the last one by the core."""
        tasks = self.batch.get(picker)
        if tasks is None or picker.left > 1:
            return False
        del self.batch[picker]
        tasks = sorted(tasks, key=lambda t: t.number)
        for task in tasks[:-1]:
            self.sim.finish_task(picker, task)
        picker.left = 0
        picker.task = tasks[-1]
        self.sim.finish(picker)
        return True

    def put_back(self, picker, task):
        """The batch of `picker` ends without `task`: its other tasks wait in the task queue again."""
        for other in self.batch.pop(picker):
            if other is not task:
                other.state = WAITING
                other.picker = None

    def on_drop(self, task, was):
        if was == PICKING and task.picker in self.batch:
            self.put_back(task.picker, task)

    def on_requeue(self, picker, task):
        if picker in self.batch:
            self.put_back(picker, task)

    def picker_fields(self, picker):
        return [self.joined[picker]]
