"""Fire: FIRE starts fire service, in which every car goes to the recall floor and is parked there with its door
open, and CLEAR ends it."""

from ..core_names import DOWN, LEFT, MOVING, NONE, OPEN, UP
from ..feature import Feature


def leaving_service(sim, car):
    """Whether `car` is going out of service or out of service (feature service)."""
    service = sim.feature("service")
    return service is not None and (car in service.pending or car in service.back_at)


class Fire(Feature):
    NAME = "fire"
    COMMANDS = ("FIRE", "CLEAR")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.on = False
        self.floor = 0 if params["floor"] == "LOBBY" else sim.n_floors - 1  # the recall floor
        self.toward = DOWN if params["floor"] == "LOBBY" else UP  # the direction toward it
        self.parked = set()
        self.fire_ticks = 0

    def recalled(self, car):
        """Whether `car` is under recall: fire service is on and the car is not going out of service or out."""
        return self.on and not leaving_service(self.sim, car)

    def is_parked(self, car):
        return car in self.parked and self.recalled(car)

    def command(self, name, fields):
        if name == "FIRE" and not self.on:
            self.on = True
            self.sim.emit("FIRE")
            for floor, direction in list(self.sim.assigned):
                self.sim.unassign(floor, direction)
            for car in self.sim.cars:
                if car.state == OPEN and self.recalled(car):
                    self.sim.close(car)
        elif name == "CLEAR" and self.on:
            self.sim.emit("CLEAR")
            for car in self.sim.cars:
                if self.is_parked(car):
                    car.left = self.sim.dwell_ticks(car)
            self.on = False
            self.parked.clear()

    def eligible(self, car, floor, direction):
        return not self.on

    def can_board(self, p, car):
        return not self.recalled(car)

    def targets(self, car):
        return (self.floor,) if self.recalled(car) else ()

    def on_reach(self, car):
        if car.state != MOVING or not self.recalled(car):
            return
        if car.floor == self.floor:
            self.sim.open(car)
        else:  # a car moving away turns back and goes on, so that it is never idle away from the recall floor
            car.dir = self.toward

    def passes(self, car):
        return self.recalled(car)  # it goes on toward the recall floor, which is one of its stops

    def depart_instead(self, car):
        if not self.recalled(car):
            return False
        if car.floor == self.floor:
            self.sim.open(car)
        else:
            self.sim.depart(car, self.toward)
        return True

    def at_recall_floor(self, car):
        return self.recalled(car) and car.floor == self.floor

    def open_direction(self, car, direction):
        return NONE if self.at_recall_floor(car) else direction

    def alights(self, p, car):
        return self.params["riders"] == "WAIT" and self.at_recall_floor(car)

    def on_alight(self, p, car):
        if p.state is None and self.alights(p, car):  # it alighted at the recall floor before its destination
            self.sim.begin_wait(p, car.floor)

    def on_open(self, car):
        if not self.at_recall_floor(car):
            return
        if self.params["riders"] == "LEAVE":
            for p in list(car.riders):
                self.sim.emit("EVACUATE", p.name, car.name)
                self.sim.terminate(p, LEFT)
        self.sim.emit("RECALL", car.name, car.floor)
        self.parked.add(car)

    def hold_door(self, car):
        if self.is_parked(car):
            car.left = 1
            return True
        return False

    def close_instead(self, car):
        """A parked car that begins to close its door, as when it nudges, is no longer parked from then on, also when
        it reopens before its CLOSE event (Doortime)."""
        self.parked.discard(car)
        return False

    def on_close(self, car):
        self.parked.discard(car)

    def on_step(self, step):
        if step == "TALLY" and self.on:
            self.fire_ticks += 1

    def report(self):
        return [f"FIRETIME {self.fire_ticks}"]
