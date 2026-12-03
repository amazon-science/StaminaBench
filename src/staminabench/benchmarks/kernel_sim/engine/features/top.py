"""Top processes: the command TOP writes the k processes with the most CPU time, or the largest share of their age."""

from ..feature import Feature


class Top(Feature):
    NAME = "top"
    COMMANDS = ("TOP",)

    def share(self, proc):
        """⌊100 × CPU time / age⌋, where the age runs from creation to now or to the finish tick; 0 for age 0."""
        age = (self.sim.t if proc.finish is None else proc.finish) - proc.created
        return 100 * proc.cpu_time // age if age else 0

    def command(self, name, fields):
        procs = self.sim.procs if self.params["scope"] == "ALL" else self.sim.live()
        if self.params["order"] == "CPU":
            procs = sorted(procs, key=lambda p: -p.cpu_time)  # stable: creation order among ties
        else:
            procs = sorted(procs, key=lambda p: -self.share(p))
        chosen = procs[:int(fields["n"])]
        if not chosen:
            self.sim.emit("TOP", "-")
        for proc in chosen:
            self.sim.emit("TOP", proc.name, proc.cpu_time, self.share(proc))
