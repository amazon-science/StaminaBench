"""Interactivity bonus: a bonus from -k to k that grows by 1 when a process blocks and shrinks by 1 when it expires,
and raises or lowers its effective priority by as many levels."""

from ..feature import Feature


class Interactive(Feature):
    NAME = "interactive"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.bonus = {}  # proc -> its bonus

    def on_create(self, proc, parent):
        self.bonus[proc] = self.bonus[parent] if parent is not None and self.params["child"] == "PARENT" else 0

    def change(self, proc, step):
        bound = self.params["bound"]
        self.bonus[proc] = max(-bound, min(bound, self.bonus[proc] + step))

    def priority(self, proc, value):
        bonus = self.bonus[proc]
        return self.sim.raised(value, bonus) if bonus >= 0 else self.sim.lowered(value, -bonus)

    def on_block(self, proc):
        self.change(proc, 1)

    def on_leave_cpu(self, proc, how):
        if how == "EXPIRE":
            self.change(proc, -1)

    def proc_fields(self, proc):
        return (self.bonus[proc],)
