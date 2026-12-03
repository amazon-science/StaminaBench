"""Setups: job families, and the setup of a machine that starts a job of another family."""

from ..feature import Feature


class Setups(Feature):
    NAME = "setups"
    RELEASE_KEYS = ("fam",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.family = {}  # job -> family
        self.machine_family = {}  # machine -> family of the last job that started on it
        self.left = {}  # machine -> run steps of setup left
        self.count = {m: 0 for m in sim.machines}

    def family_of(self, job):
        return self.family.get(job, 1)

    def on_release(self, job, fields):
        if "fam" in fields:
            self.family[job] = int(fields["fam"])

    def on_create(self, job, parent):
        if parent is not None:
            self.family[job] = self.family_of(parent)

    def on_start(self, job, machine):
        last = self.machine_family.get(machine)
        family = self.family_of(job)
        self.machine_family[machine] = family
        if last == family or (last is None and not self.params["first"]):
            self.left.pop(machine, None)
            return
        self.sim.emit("SETUP", machine.name, family)
        self.count[machine] += 1
        self.left[machine] = self.params["ticks"]

    def on_leave_machine(self, job, machine, how):
        self.left.pop(machine, None)

    def in_setup(self, machine):
        return self.left.get(machine, 0) > 0

    def skips_tick(self, job, machine):
        """The run step asks the features in registry order until one skips the tick: a setup tick happens in a run
        step in which no feature before setups skipped the tick."""
        if not self.in_setup(machine):
            return False
        self.left[machine] -= 1
        return True

    def report(self):
        return [f"SETUPS {m.name} {self.machine_family.get(m, '-')} {self.count[m]}" for m in self.sim.machines]
