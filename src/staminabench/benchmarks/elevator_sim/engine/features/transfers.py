"""Transfers: a passenger whose trip crosses the sky lobby rides to the sky lobby first, transfers there and waits
again for the rest of its trip; it may board the car it left (ANY) or not while that car stays open (OTHER)."""

from ..feature import Feature


class Transfers(Feature):
    NAME = "transfers"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.sky = sim.n_floors // 2
        self.final = {}  # passenger -> (its final destination, its GOTO events when it got it)
        self.left_car = {}  # passenger who transferred -> the car it alighted from, until that car closes its door
        #                     or the passenger transfers again
        self.just = None  # the passenger who has just transferred, until its on_alight
        self.count = {}  # passenger -> TRANSFER events

    def gotos(self, p):
        redirect = self.sim.feature("redirect")
        return redirect.gotos.get(p, 0) if redirect is not None else 0

    def going(self, p):
        """Whether `p` is going to transfer: its destination is the sky lobby, and no GOTO came since it got it."""
        return p in self.final and self.final[p][1] == self.gotos(p)

    def rerouted(self, p):
        """The rider `p` got a new destination as its destination was closed (floorclose): when that is its onward
        floor, it is no longer going to transfer."""
        if self.going(p) and self.final[p][0] == p.dest:
            del self.final[p]

    def transfers_at(self, p, floor):
        """Whether `p`, arriving at its destination `floor`, transfers there."""
        return self.going(p)

    def crosses(self, floor, dest):
        sky, trips = self.sky, self.params["trips"]
        up = floor < sky < dest
        if trips == "ALL":
            return up or floor > sky > dest
        return up and (trips == "UP" or floor == 0)

    def on_call_event(self, p):
        if self.going(p):
            return
        self.final.pop(p, None)
        if self.crosses(p.floor, p.dest):
            self.final[p] = (p.dest, self.gotos(p))
            p.dest = self.sky

    def arrive_instead(self, p, floor):
        if not self.going(p):
            return False
        p.dest = self.final.pop(p)[0]
        self.left_car.pop(p, None)  # only the car that it left at its last transfer counts
        self.count[p] = self.count.get(p, 0) + 1
        self.sim.emit("TRANSFER", p.name)
        self.just = p
        self.sim.begin_wait(p, floor)
        return True

    def on_alight(self, p, car):
        if self.just is p and self.params["board"] == "OTHER":
            self.left_car[p] = car
        self.just = None

    def on_step(self, step):
        self.just = None

    def can_board(self, p, car):
        return self.left_car.get(p) is not car

    def on_close(self, car):
        for p in [q for q, c in self.left_car.items() if c is car]:
            del self.left_car[p]

    def passenger_fields(self, p):
        return [self.count.get(p, 0)]
