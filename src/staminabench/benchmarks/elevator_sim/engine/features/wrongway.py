"""Wrongway: when no passenger who may board an open car waits at its floor in its direction, the passengers who
wait there in the opposite direction board it (ALWAYS), or those of them who have waited long enough (TIRED)."""

from ..core_names import NONE, WAITING, opposite, step_of
from ..feature import Feature


class Wrongway(Feature):
    NAME = "wrongway"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {}  # waiting passenger -> its wait at its floor
        self.wrong = set()  # the passengers of the current boarding line who board the wrong way
        self.riding = set()  # riders who boarded the wrong way, until they alight or terminate
        self.away = {}  # passenger -> floors it rode away from its destination

    def on_wait(self, p):
        self.count[p] = 0

    def tired(self, p):
        return self.params["mode"] == "ALWAYS" or self.count[p] >= self.params["after"]

    def board_order(self, passengers, car):
        self.wrong = set()
        if passengers:
            return passengers
        sim = self.sim
        line = [p for p in sim.hall[car.floor]
                if p.direction() == opposite(car.dir) and sim.may_board(p, car) and self.tired(p)]
        for f in sim.features:  # the order of the features before it, as for the passengers in its direction
            if f is self:
                break
            line = f.board_order(line, car)
        self.wrong = set(line)
        return line

    def on_board(self, p, car):
        if p in self.wrong:
            self.wrong.discard(p)
            self.riding.add(p)
            self.sim.emit("WRONGWAY", p.name, car.name)

    def on_alight(self, p, car):
        self.riding.discard(p)

    def on_terminate(self, p):
        self.riding.discard(p)

    def on_close(self, car):
        """A car with a wrong-way rider and no work beyond its floor in its direction turns as it closes, so that it
        does not open again and again for its call of its floor that its riders keep from boarding."""
        sim, d = self.sim, car.dir
        if (d != NONE and any(p in self.riding for p in car.riders) and not sim.work_beyond(car, car.floor, d)
                and sim.work_beyond(car, car.floor, opposite(d))):
            car.dir = opposite(d)

    def on_reach(self, car):
        before = car.floor - step_of(car.dir)
        for p in car.riders:
            if abs(car.floor - p.dest) > abs(before - p.dest):
                self.away[p] = self.away.get(p, 0) + 1

    def on_step(self, step):
        if step == "TALLY":
            for p in self.sim.passengers:
                if p.state == WAITING:
                    self.count[p] += 1

    def passenger_fields(self, p):
        return [self.away.get(p, 0)]
