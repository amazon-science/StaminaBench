"""Credit: an order of a customer (the ORDER key `cust`) whose units would take the customer's owed units over the
limit is rejected (REJECT) or kept out of the allocation step until it fits (WAIT)."""

from ..core_names import REJECTED, TERMINATED
from ..feature import Feature


class Credit(Feature):
    NAME = "credit"
    ORDER_KEYS = ("cust",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.customer = {}  # order -> its customer
        self.kept = []  # orders kept out, in the order of their numbers
        self.orders = {}  # customer -> number of its orders
        self.over = {}  # customer -> number of its orders that were over the limit when placed

    def owed(self, customer, but=None):
        """The units not yet shipped of the customer's orders that have not terminated and are not kept out, other
        than `but`."""
        return sum(o.units() - o.shipped() for o, c in self.customer.items()
                   if c == customer and o is not but and o.state not in TERMINATED and o not in self.kept)

    def fits(self, order):
        return self.owed(self.customer[order], order) + order.units() <= self.params["limit"]

    def on_order(self, order, fields):
        if "cust" not in fields:
            return
        customer = fields["cust"]
        self.orders[customer] = self.orders.get(customer, 0) + 1
        self.over.setdefault(customer, 0)
        self.customer[order] = customer
        if self.fits(order):
            return
        self.over[customer] += 1
        if self.params["mode"] == "REJECT":
            self.sim.emit("REJECTED", order.name)
            self.sim.terminate(order, REJECTED)
        else:
            self.kept.append(order)

    def on_placed(self, order):
        if order in self.kept:
            self.sim.emit("CREDIT", order.name)

    def on_terminate(self, order):
        if order in self.kept:
            self.kept.remove(order)

    def before_step(self, step):
        if step != "ALLOCATION":
            return
        for order in list(self.kept):
            if self.fits(order):
                self.kept.remove(order)
                self.sim.emit("CREDIT_OK", order.name)

    def takes_part(self, order):
        return order not in self.kept

    def report(self):
        lines = []
        for customer in sorted(self.orders):
            shipped = sum(o.shipped() for o, c in self.customer.items() if c == customer)
            lines.append(f"CUSTOMER {customer} {self.orders[customer]} {self.over[customer]} {shipped} "
                         f"{self.owed(customer)}")
        return lines
