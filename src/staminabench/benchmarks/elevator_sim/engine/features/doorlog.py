"""Door log: CAR fields that count the door cycles of a car (from an OPEN event to the next CLOSE event), the wasted
ones (no passenger used the door), the longest one, and the quiet ticks (open at the tally step, nobody used the door
in that tick); a use is a BOARD or an ALIGHT event (ANY) or a BOARD event only (BOARD)."""

from ..core_names import OPEN
from ..feature import Feature

COUNTS = ("cycles", "wasted", "longest", "quiet")


class Doorlog(Feature):
    NAME = "doorlog"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.start = {}  # car -> tick of the OPEN event of its door cycle, while the cycle lasts
        self.used = {}  # car -> whether a passenger used its door in its door cycle, while the cycle lasts
        self.early = set()  # cars whose riders alighted as the car opened, before its OPEN hooks (on_open)
        self.last_use = {}  # car -> tick at which a passenger last used its door
        self.count = {car: dict.fromkeys(COUNTS, 0) for car in sim.cars}

    def use(self, car):
        self.last_use[car] = self.sim.t
        if car in self.start:
            self.used[car] = True
        else:  # the riders alight in Simulator.open before the hooks on_open: the use is of the cycle it begins
            self.early.add(car)

    def on_board(self, p, car):
        self.use(car)

    def on_alight(self, p, car):
        if self.params["use"] == "ANY":
            self.use(car)

    def on_open(self, car):
        assert car not in self.start, f"car {car.name} opens during a door cycle"
        self.start[car] = self.sim.t
        self.used[car] = car in self.early
        self.early.discard(car)

    def on_close(self, car):
        self.early.discard(car)  # a car that became OPEN without an OPEN event began no cycle (see Doortime)
        if car not in self.start:
            return
        count = self.count[car]
        count["cycles"] += 1
        count["wasted"] += not self.used.pop(car)
        count["longest"] = max(count["longest"], self.sim.t - self.start.pop(car))

    def on_step(self, step):
        if step == "TALLY":
            for car in self.sim.cars:
                if car.state == OPEN and self.last_use.get(car) != self.sim.t:
                    self.count[car]["quiet"] += 1

    def car_fields(self, car):
        return [self.count[car][key] for key in COUNTS]
