"""Pinning: the step U<k> pins the operation right after it to the machine of number k of its station. At a station
without that machine, the operation has no pin machine (missing ANY) or is pinned to the last machine (TOP). A pinned
job starts only on its pin machine (mode ONLY), or also on another machine while its pin machine does not count as
idle (PREFER). A job restricted by Eligibility, one that Last machine makes wait for its last machine, and a job that
is not urgent pinned to the kept machine of Reserve (kept TOP) are not restricted by the pin."""

from ..feature import Feature


class Pinning(Feature):
    NAME = "pinning"
    STEPS = ("U",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.starts = {m: 0 for m in sim.machines}  # START events of pinned operations

    def step(self, job, op, arg):
        self.sim.emit("PIN", job.name, arg)
        return False

    def pin(self, job):
        """The number of the pin of the operation of `job`: the step right before it is U<k>. Else None."""
        if job.pc == 0:
            return None
        op, arg = job.route[job.pc - 1]
        return arg if op == "U" else None

    def exempt(self, job, station):
        """Whether the rules of Eligibility or Last machine, which win, restrict `job` at `station` instead."""
        eligibility = self.sim.feature("eligibility")
        if eligibility is not None and job in eligibility.only:
            return True
        last = self.sim.feature("lastmachine")
        return last is not None and last.params["wait"] and (job, station) in last.last

    def pin_machine(self, job, station):
        """The machine of `station` that the pin of `job` restricts it to, or None when it is not restricted."""
        k = self.pin(job)
        if k is None or self.exempt(job, station):
            return None
        machines = self.sim.station_machines(station)
        if k <= len(machines):
            target = machines[k - 1]
        elif self.params["missing"] == "TOP":
            target = machines[-1]
        else:
            return None
        reserve = self.sim.feature("reserve")
        if (reserve is not None and reserve.params["kept"] == "TOP" and not reserve.urgent(job)
                and target is reserve.kept_machine(station)):
            return None  # the reserve wins: a job that is not urgent never starts on the kept machine
        return target

    def can_start(self, job, machine):
        target = self.pin_machine(job, machine.station)
        if target is None or machine is target:
            return True
        return self.params["mode"] == "PREFER" and target not in self.sim.idle_machines(machine.station)

    def on_start(self, job, machine):
        if self.pin(job) is not None:
            self.starts[machine] += 1

    def report(self):
        return [f"PINS {m.name} {self.starts[m]}" for m in self.sim.machines]
