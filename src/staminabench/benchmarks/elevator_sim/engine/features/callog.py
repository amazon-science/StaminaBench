"""Call log: a hall call is served at the BOARD event that makes it go off (LAST) or at the first BOARD event of one
of its passengers since it went on (FIRST): the event SERVED gives the car and the ticks since the call went on, and
a report line per direction counts the calls that went on and those served."""

from ..core_names import DOWN, UP
from ..feature import Feature


class Callog(Feature):
    NAME = "callog"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.call_of = {}  # waiting passenger -> (floor, direction) of the hall call it waits in
        self.since = {}  # (floor, direction) -> tick at which the call went on, until it is served
        self.went_on = {UP: 0, DOWN: 0}
        self.served = {UP: [], DOWN: []}  # the ticks of the SERVED events of each direction

    def on_call_event(self, p):
        sim = self.sim
        key = (p.floor, p.direction())
        self.call_of[p] = key
        if not sim.in_call(p):
            return
        if not any(q is not p and q.direction() == key[1] and sim.in_call(q) for q in sim.hall[p.floor]):
            self.since[key] = sim.t
            self.went_on[key[1]] += 1

    def on_board(self, p, car):
        key = self.call_of.pop(p)
        if key not in self.since:
            return  # FIRST: the call was served since it went on
        if self.params["at"] == "LAST" and self.sim.call_on(*key):
            return
        ticks = self.sim.t - self.since.pop(key)
        self.served[key[1]].append(ticks)
        self.sim.emit("SERVED", key[0], key[1], car.name, ticks)

    def report(self):
        return [" ".join(str(x) for x in ["CALLOG", d, self.went_on[d], len(self.served[d]), sum(self.served[d]),
                                           max(self.served[d], default=0)]) for d in (UP, DOWN)]
