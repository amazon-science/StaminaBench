"""Couriers: a passenger with the CALL key `via` first travels to the via floor; when it arrives there it begins to
wait again for its destination, at once (NOW) or after a pause in the state PAUSED (PAUSE)."""

from ..feature import Feature

PAUSED = "PAUSED"


class Couriers(Feature):
    NAME = "couriers"
    CALL_KEYS = ("via",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.final = {}  # courier on its first leg -> the floor `to` of its CALL command
        self.last = set()  # couriers on their last leg
        self.legs = {}  # courier -> legs finished
        self.paused = {}  # paused courier -> (its via floor, the tick at which it begins to wait)

    def on_call(self, p, fields):
        if "via" in fields:
            self.final[p] = p.dest
            self.legs[p] = 0
            p.dest = int(fields["via"])

    def arrive_instead(self, p, floor):
        if p not in self.final and p not in self.last:
            return False
        transfers = self.sim.feature("transfers")
        if transfers is not None and transfers.transfers_at(p, floor):
            return False
        self.legs[p] += 1
        if p in self.last:  # the end of its last leg
            self.last.discard(p)
            return False
        final = self.final.pop(p)
        if floor == final:  # a GOTO made the floor `to` the destination of its first leg: its trip ends
            return False
        p.dest = final
        self.last.add(p)
        if self.params["resume"] == "NOW":
            self.sim.begin_wait(p, floor)
        else:
            p.state = PAUSED
            self.paused[p] = (floor, self.sim.t + self.params["pause"])
        return True

    def on_step(self, step):
        if step != "MOTION":
            return
        for p in self.sim.passengers:
            if p.state == PAUSED and self.paused[p][1] == self.sim.t:
                floor, _ = self.paused.pop(p)
                self.sim.begin_wait(p, floor)

    def passenger_fields(self, p):
        return [self.legs.get(p, "-")]
