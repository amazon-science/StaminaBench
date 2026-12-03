"""Trip logs: PASSENGER fields with the boardings of a passenger, the car of its last one, the tick of its first
boarding or of its last alighting, and the floors it rode."""

from ..core_names import MOVING
from ..feature import Feature


class Tripslog(Feature):
    NAME = "tripslog"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.boards = {}  # passenger -> its BOARD events
        self.last_car = {}  # passenger -> the car of its last BOARD event
        self.tick = {}  # passenger -> the tick of its first BOARD event (FIRST_BOARD) or last ALIGHT event
        self.floors = {}  # passenger -> the floors it rode
        self.aboard = {}  # car -> its riders at the start of the tick, for a car that is moving then

    def on_board(self, p, car):
        self.boards[p] = self.boards.get(p, 0) + 1
        self.last_car[p] = car
        if self.params["tick"] == "FIRST_BOARD":
            self.tick.setdefault(p, self.sim.t)

    def on_alight(self, p, car):
        if self.params["tick"] == "LAST_ALIGHT":
            self.tick[p] = self.sim.t

    def add_floor(self, riders):
        for p in riders:
            self.floors[p] = self.floors.get(p, 0) + 1

    def on_step(self, step):
        if step == "START":  # the riders that a moving car carries to the floor it reaches in this tick
            self.aboard = {car: list(car.riders) for car in self.sim.cars if car.state == MOVING}

    def on_reach(self, car):
        if self.params["floors"] == "REACHED":
            self.add_floor(self.aboard[car])

    def on_go_on(self, car):
        if self.params["floors"] == "PASSED":
            self.add_floor(car.riders)

    def passenger_fields(self, p):
        car = self.last_car.get(p)
        return [self.boards.get(p, 0), "-" if car is None else car.name, self.tick.get(p, "-"),
                self.floors.get(p, 0)]
