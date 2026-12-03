"""Lockout: secured floors, to or from which only passengers with a badge travel; a passenger without a badge whose
trip needs one is refused."""

from ..core_names import LEFT, TERMINATED, WAITING
from ..feature import Feature


class Lockout(Feature):
    NAME = "lockout"
    CALL_KEYS = ("badge",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        top = sim.n_floors - 1
        self.secured = {top} if params["floors"] == "TOP" else {top - 1, top}
        self.badges = set()  # the passengers with a badge
        self.denied = 0  # DENIED events

    def on_call(self, p, fields):
        if "badge" in fields:
            self.badges.add(p)

    def may_go_to(self, p, floor):
        """Whether `p` may travel to `floor`."""
        return p in self.badges or self.params["check"] == "FROM" or floor not in self.secured

    def may_leave(self, p, floor):
        """Whether `p` may travel from `floor`."""
        return p in self.badges or self.params["check"] == "TO" or floor not in self.secured

    def deny(self, p):
        self.denied += 1
        self.sim.emit("DENIED", p.name)
        self.sim.terminate(p, LEFT)

    def on_wait(self, p):
        if p.state == WAITING and not (self.may_leave(p, p.floor) and self.may_go_to(p, p.dest)):
            self.deny(p)

    def before_command(self, name, fields):
        """A GOTO command to a floor that its passenger may not travel to: the passenger is refused first, and the
        GOTO then fails, as its passenger has terminated."""
        if name != "GOTO":
            return
        p = self.sim.by_name.get(fields["name"])
        if p is not None and p.state not in TERMINATED and not self.may_go_to(p, int(fields["to"])):
            self.deny(p)

    def report(self):
        return [f"DENIALS {self.denied}"]
