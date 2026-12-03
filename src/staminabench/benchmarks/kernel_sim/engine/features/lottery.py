"""The policy LOTTERY: a linear congruential generator, tickets by the band of the effective priority, and one draw
per dispatch over the ready queue in queue order."""

from ..feature import Feature
from .slices import band

MULTIPLIER, INCREMENT, MODULUS, SHIFT = 1103515245, 12345, 2 ** 31, 65536


class Lottery(Feature):
    NAME = "lottery"
    POLICIES = ("LOTTERY",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.number = params["seed"]

    def tickets(self, proc):
        return self.params["tickets"][band(self.sim, proc)]

    def winner(self, ready):
        draw = (self.number // SHIFT) % sum(self.tickets(p) for p in ready)
        for proc in ready:
            draw -= self.tickets(proc)
            if draw < 0:
                return proc
        raise AssertionError("the draw is below the total of the tickets")

    def order(self, ready):
        if not ready:
            return []
        first = self.winner(ready)
        return [first] + [p for p in ready if p is not first]

    def slice_of(self, proc):
        return self.sim.spec["slice"]

    def on_dispatch(self, proc, cpu):
        self.number = (self.number * MULTIPLIER + INCREMENT) % MODULUS
