"""Lot sizes: the release key qty, operations that take longer for a larger quantity, and the quantities of the lots
of a split and of a join."""

from ..feature import Feature

MAX_QTY = 4


class Lotsize(Feature):
    NAME = "lotsize"
    RELEASE_KEYS = ("qty",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.qty = {}  # job -> quantity

    def quantity(self, job):
        return self.qty.get(job, 1)

    def on_release(self, job, fields):
        if "qty" in fields:
            self.qty[job] = int(fields["qty"])

    def on_create(self, job, parent):
        if parent is not None:
            self.qty[job] = self.quantity(parent)

    def operation_ticks(self, job, ticks):
        q = self.quantity(job)
        return ticks * q if self.params["mode"] == "MUL" else ticks + q - 1

    def on_split(self, job, children):
        q = self.quantity(job)
        n = len(children) + 1
        for child in children:
            self.qty[child] = max(1, q // n)
        self.qty[job] = q - (n - 1) * (q // n)

    def on_join(self, keeper, merged):
        self.qty[keeper] = min(MAX_QTY, sum(self.quantity(j) for j in [keeper] + merged))

    def job_fields(self, job):
        return (self.quantity(job),)
