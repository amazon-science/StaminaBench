"""Process table: the command PS writes a line per live process with its state, its priority, its effective priority,
the ticks it has run in its current or kept time slice and the length of its time slice."""

from ..core_names import RUNNING
from ..feature import Feature


class Ps(Feature):
    NAME = "ps"
    COMMANDS = ("PS",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.due = 0  # process tables to write after the dispatch step of this tick

    def command(self, name, fields):
        if self.params["when"] == "COMMAND":
            self.write()
        else:
            self.due += 1

    def on_step(self, step):
        if step == "DISPATCH":
            for _ in range(self.due):
                self.write()
            self.due = 0

    def slice_fields(self, proc):
        """The ticks run in its current or kept time slice (0 when it starts a new one at its next dispatch) and the
        length of its time slice at this moment, or `-` twice without time slices."""
        length = self.sim.current_slice(proc)
        if length is None:
            return "-", "-"
        return (proc.used if proc.state == RUNNING or proc.keep else 0), length

    def write(self):
        procs = self.sim.live()
        if self.params["order"] == "URGENCY":
            procs = sorted(procs, key=lambda p: -self.sim.rank(p))  # stable: creation order among ties
        if not procs:
            self.sim.emit("PS", "-")
        for proc in procs:
            self.sim.emit("PS", proc.name, proc.state, proc.prio, self.sim.effective(proc), *self.slice_fields(proc))
