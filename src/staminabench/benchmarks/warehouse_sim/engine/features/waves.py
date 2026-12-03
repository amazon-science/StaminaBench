"""Waves: a placed order takes part in the allocation step only once a wave released it. A wave happens at the start of
the allocation step of every wave tick (every `period` ticks from tick 0) and releases the open orders that wait for
one: all of them (ALL), or at most `size`, those with the smallest numbers (SIZE) or the most urgent (PRIORITY)."""

from ..core_names import OPEN
from ..feature import Feature


class Waves(Feature):
    NAME = "waves"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.wave_of = {}  # released order -> the number of the wave that released it
        self.waves = 0

    def takes_part(self, order):
        return order in self.wave_of

    def before_step(self, step):
        sim = self.sim
        if step != "ALLOCATION" or sim.t % self.params["period"] != 0:
            return
        waiting = [o for o in sim.orders if o.state == OPEN and o not in self.wave_of]
        mode = self.params["mode"]
        if mode == "PRIORITY":
            waiting.sort(key=lambda o: (o.prio, o.number))
        if mode != "ALL":
            waiting = sorted(waiting[:self.params["size"]], key=lambda o: o.number)
        if not waiting:
            return
        self.waves += 1
        for order in waiting:
            self.wave_of[order] = self.waves
        sim.emit("WAVE", self.waves, ",".join(o.name for o in waiting))

    def order_fields(self, order):
        return [self.wave_of.get(order, 0)]
