"""Checks: every `every`-th picking end (counted per picker or over the warehouse) is checked: instead of finishing
its task, the picker stays busy `ticks` more ticks (`CHECK <picker> <task>`) and finishes the task after the check."""

from ..core_names import BUSY, PICKING, task_name
from ..feature import Feature


class Checks(Feature):
    NAME = "checks"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {p: 0 for p in sim.pickers}  # PICKER: the picking ends of each picker
        self.total = 0  # WAREHOUSE: the picking ends of all pickers
        self.starting = {}  # picker whose check begins at its turn in this completion step -> the task it names
        self.checking = set()  # pickers whose task (or batch) is being checked
        self.checks = {p: 0 for p in sim.pickers}

    def tasks(self, picker):
        """The tasks whose picking ends together: the batch of the picker (see batching), by number, or its task."""
        batching = self.sim.feature("batching")
        batch = batching.batch.get(picker) if batching is not None else None
        return sorted(batch, key=lambda t: t.number) if batch else [picker.task]

    def counted(self, picker):
        if self.params["count"] == "WAREHOUSE":
            self.total += 1
            return self.total
        self.count[picker] += 1
        return self.count[picker]

    def before_step(self, step):
        """The pickers whose picking ends in this completion step (remaining ticks 1) count it, in picker order."""
        if step != "COMPLETION":
            return
        sim = self.sim
        for picker in sim.pickers:
            if (picker.state != BUSY or picker.left != 1 or picker in self.checking
                    or any(f.stands_still(picker) for f in sim.features)):
                continue
            named = None
            for task in self.tasks(picker):
                if self.counted(picker) % self.params["every"] == 0 and named is None:
                    named = task
            if named is not None:
                self.starting[picker] = named
                # One more tick, so that no feature before this one (batching) finishes the picker at its turn in
                # this step: the check begins there instead (completion_instead).
                picker.left += 1

    def completion_instead(self, picker):
        task = self.starting.pop(picker, None)
        if task is None:
            return False
        self.checking.add(picker)
        self.checks[picker] += 1
        picker.left = self.params["ticks"]
        self.sim.emit("CHECK", picker.name, task_name(task))
        return True

    def on_picked(self, picker, task):
        self.checking.discard(picker)

    def on_drop(self, task, was):
        if was == PICKING:
            self.checking.discard(task.picker)

    def on_requeue(self, picker, task):
        self.checking.discard(picker)

    def picker_fields(self, picker):
        return [self.checks[picker]]
