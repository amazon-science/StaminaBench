"""Errands: a passenger with the CALL key `stay` stays at its destination for some ticks, then goes back."""

from ..core_names import DONE
from ..feature import Feature

AWAY = "AWAY"


class Errands(Feature):
    NAME = "errands"
    CALL_KEYS = ("stay",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.stay = {}  # passenger -> ticks of its errand, until it goes on it
        self.away = {}  # passenger who went on its errand -> (floor of the errand, tick at which it comes back)
        self.trips = {}  # passenger -> times it entered AWAY or DONE

    def on_call(self, p, fields):
        if "stay" in fields:
            self.stay[p] = int(fields["stay"])

    def back_floor(self, p):
        """The floor that `p`, at its destination, goes back to."""
        if self.params["back"] == "LOBBY" and p.dest != 0:
            return 0
        return p.origin

    def count_trip(self, p):
        self.trips[p] = self.trips.get(p, 0) + 1

    def arrive_instead(self, p, floor):
        if p not in self.stay or self.back_floor(p) == floor:
            return False
        back = self.back_floor(p)
        self.sim.emit("ERRAND", p.name, floor, back)
        self.away[p] = (floor, self.sim.t + self.stay.pop(p))
        p.dest = back
        p.state = AWAY
        self.count_trip(p)
        return True

    def on_terminate(self, p):
        if p.state == DONE:
            self.count_trip(p)

    def on_step(self, step):
        if step != "COMMANDS":
            return
        for p in self.sim.passengers:
            if p.state == AWAY and self.away[p][1] == self.sim.t:
                self.sim.begin_wait(p, self.away[p][0])

    def passenger_fields(self, p):
        return [self.trips.get(p, 0)]
