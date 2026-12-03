"""Zones: items whose names start with a letter from a to m are in zone 1, the others in zone 2. Pickers either have
a zone of their own (FIXED) or prefer the zone of the last task they began (PREFER)."""

from ..feature import Feature


def zone(item):
    return 1 if item[0] <= "m" else 2


def task_zone(task):
    return zone(task.line.item)


class Zones(Feature):
    NAME = "zones"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.last = {}  # picker -> the zone of the last task it began
        self.switches = {p: 0 for p in sim.pickers}

    def home(self, picker):
        """FIXED: the zone of the picker (P1 zone 1, P2 zone 2), or None when it picks every zone (P3, or the only
        picker)."""
        if len(self.sim.pickers) == 1 or picker.index == 2:
            return None
        return picker.index + 1

    def preferred(self, picker):
        if self.params["mode"] == "FIXED":
            return self.home(picker)
        return self.last.get(picker)

    def can_take(self, picker, task):
        if self.params["mode"] != "FIXED" or self.params["help"] == "YES":
            return True
        home = self.home(picker)
        return home is None or task_zone(task) == home

    def task_order(self, tasks, picker):
        first = self.preferred(picker)
        if first is None:
            return tasks
        return sorted(tasks, key=lambda task: task_zone(task) != first)  # stable: the task order within a zone

    def on_pick(self, picker, task):
        z = task_zone(task)
        if picker in self.last and self.last[picker] != z:
            self.switches[picker] += 1
        self.last[picker] = z

    def picker_fields(self, picker):
        return [self.switches[picker]]
