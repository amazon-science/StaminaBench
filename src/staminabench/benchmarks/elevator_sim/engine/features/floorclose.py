"""Floorclose: the commands CLOSEFLOOR and OPENFLOOR close a floor and open it again; cars pass a closed floor, and
the riders bound for it get another destination."""

from ..core_names import LEFT, OPEN, WAITING
from ..feature import Feature


class Floorclose(Feature):
    NAME = "floorclose"
    COMMANDS = ("CLOSEFLOOR", "OPENFLOOR")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.closed = set()
        self.closes = 0  # CLOSEFLOOR events
        self.shut = 0  # SHUT_OUT events
        self.rerouted = 0  # REROUTE events

    def command(self, name, fields):
        floor = int(fields["floor"])
        if name == "CLOSEFLOOR":
            if floor == 0 or floor in self.closed:
                self.sim.emit("CLOSEFLOOR_FAILED", floor)
                return
            self.closed.add(floor)
            self.closes += 1
            self.sim.emit("CLOSEFLOOR", floor)
            if self.params["waiting"] == "LEAVE":
                for p in list(self.sim.hall[floor]):
                    self.shut_out(p)
            self.drop_calls()
        elif floor in self.closed:
            self.closed.discard(floor)
            self.sim.emit("OPENFLOOR", floor)
        else:
            self.sim.emit("OPENFLOOR_FAILED", floor)

    def shut_out(self, p):
        self.shut += 1
        self.sim.emit("SHUT_OUT", p.name, p.floor)
        self.sim.terminate(p, LEFT)

    def drop_calls(self):
        """The hall calls that went off as their passengers stopped counting lose their cars, at once."""
        for floor, direction in list(self.sim.assigned):
            self.sim.refresh_call(floor, direction)

    def counts_in_call(self, p):
        return p.floor not in self.closed and p.dest not in self.closed

    def can_board(self, p, car):
        return self.counts_in_call(p)

    def on_wait(self, p):
        if p.state == WAITING and p.floor in self.closed:
            self.shut_out(p)

    def passes(self, car):
        return car.floor in self.closed

    def target(self, p):
        """The floor that the rider `p`, bound for a closed floor, travels to instead."""
        if self.params["riders"] == "LOBBY":
            return 0
        lockout = self.sim.feature("lockout")
        floors = [f for f in range(self.sim.n_floors) if f not in self.closed
                  and (lockout is None or lockout.may_go_to(p, f))]
        return min(floors, key=lambda f: (abs(f - p.dest), f))

    def on_step(self, step):
        if step != "COMMANDS":
            return
        for car in self.sim.cars:
            for p in list(car.riders):
                if p.dest in self.closed:
                    p.dest = self.target(p)
                    transfers = self.sim.feature("transfers")
                    if transfers is not None:
                        transfers.rerouted(p)
                    self.rerouted += 1
                    self.sim.emit("REROUTE", p.name, p.dest)
                    if car.state == OPEN and car.floor == p.dest:
                        self.sim.alight(p, car)

    def depart_instead(self, car):
        """An idle car with a rider for its floor (after a REROUTE) opens its door there."""
        if any(p.dest == car.floor for p in car.riders):
            self.sim.open(car)
            return True
        return False

    def report(self):
        return [f"CLOSED {self.closes} {self.shut} {self.rerouted}"]
