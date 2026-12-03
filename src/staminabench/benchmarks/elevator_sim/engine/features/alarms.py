"""Alarms: a floor whose waiting line holds many passengers at a check raises a crowd alarm, once until the alarm
clears; a report line per floor counts the alarms."""

from ..feature import Feature


class Alarms(Feature):
    NAME = "alarms"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        floors = range(sim.n_floors)
        self.raised = set()  # the floors whose alarm is on
        self.alarms = dict.fromkeys(floors, 0)  # floor -> its CROWD events
        self.on = dict.fromkeys(floors, 0)  # floor -> the checks after which its alarm was on
        self.most = dict.fromkeys(floors, 0)  # floor -> the most passengers in its waiting line at a check

    def check(self):
        for floor in range(self.sim.n_floors):
            n = len(self.sim.hall[floor])
            self.most[floor] = max(self.most[floor], n)
            if floor in self.raised and n < (self.params["alarm"] if self.params["clear"] == "BELOW" else 1):
                self.raised.discard(floor)
            if floor not in self.raised and n >= self.params["alarm"]:
                self.raised.add(floor)
                self.alarms[floor] += 1
                self.sim.emit("CROWD", floor, n)
            if floor in self.raised:
                self.on[floor] += 1

    def on_step(self, step):
        if step == self.params["check"]:
            self.check()

    def report(self):
        return [f"ALARMS {floor} {self.alarms[floor]} {self.on[floor]} {self.most[floor]}"
                for floor in range(self.sim.n_floors)]
