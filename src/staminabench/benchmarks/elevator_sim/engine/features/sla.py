"""SLA: a waiting passenger whose SLA count reaches the SLA limit of its wait is late; a report line counts the late
passengers and the boardings on time and late, and a PASSENGER field counts the LATE events of each passenger."""

from ..core_names import WAITING
from ..feature import Feature


class Sla(Feature):
    NAME = "sla"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {}  # waiting passenger -> its SLA count in the wait it is in
        self.limit = {}  # waiting passenger -> the SLA limit of the wait it is in
        self.late_wait = set()  # waiting passengers who are late in the wait they are in
        self.late = 0  # LATE events
        self.lates = {}  # passenger -> its LATE events
        self.on_time = 0  # BOARD events that ended a wait that was not late
        self.boarded_late = 0  # BOARD events that ended a wait that was late

    def on_call_event(self, p):
        self.count[p] = 0
        self.limit[p] = self.params["limit"] + (abs(p.dest - p.floor) if self.params["target"] == "TRIP" else 0)
        self.late_wait.discard(p)

    def on_step(self, step):
        if step != "TALLY":
            return
        waiting = sorted((p for p in self.sim.passengers if p.state == WAITING), key=lambda p: p.wno)
        for p in waiting:
            self.count[p] += 1
            n, limit = self.count[p], self.limit[p]
            if n == limit or (self.params["repeat"] == "EVERY" and n % limit == 0):
                self.sim.emit("LATE", p.name, p.floor)
                self.late += 1
                self.lates[p] = self.lates.get(p, 0) + 1
                self.late_wait.add(p)

    def on_board(self, p, car):
        if p in self.late_wait:
            self.boarded_late += 1
            self.late_wait.discard(p)
        else:
            self.on_time += 1

    def passenger_fields(self, p):
        return [self.lates.get(p, 0)]

    def report(self):
        return [f"SLA {self.late} {self.on_time} {self.boarded_late}"]
