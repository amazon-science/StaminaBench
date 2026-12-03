"""Breakdowns: the commands DOWN and UP. A down machine takes no job; the job on it leaves it for the queue of its
station, or stays on it without being processed."""

from ..core_names import TERMINATED
from ..feature import Feature


class Breakdowns(Feature):
    NAME = "breakdowns"
    COMMANDS = ("DOWN", "UP")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.down = set()  # the machines that are down
        self.downs = {m: 0 for m in sim.machines}  # DOWN events
        self.ticks = {m: 0 for m in sim.machines}  # run steps in which the machine was down

    def command(self, name, fields):
        machine = self.sim.machine_by_name.get(fields["machine"])
        if name == "DOWN":
            if machine is None or machine in self.down:
                self.sim.emit("DOWN_FAILED", fields["machine"])
                return
            self.sim.emit("DOWN", machine.name)
            self.down.add(machine)
            self.downs[machine] += 1
            job = machine.job
            if job is None or self.params["mode"] == "STAY":
                return
            self.sim.leave_machine(job, "DOWN")
            if job.state not in TERMINATED:  # its pending cancel can end it as it leaves
                self.sim.enter_queue(job, job.at, "DOWN", head=self.params["mode"] == "HEAD")
            return
        if machine is None or machine not in self.down:
            self.sim.emit("UP_FAILED", fields["machine"])
            return
        self.sim.emit("UP", machine.name)
        self.down.discard(machine)
        if machine.job is None:
            machine.idle_since = self.sim.t  # for the IDLE machine choice, it is idle since its repair

    def machine_usable(self, machine):
        return machine not in self.down

    def may_preempt(self, first, victim):
        return victim.machine not in self.down

    def skips_tick(self, job, machine):
        """A setup tick comes first (setups is before breakdowns in registry order), so a setup goes on while the
        machine is down."""
        return machine in self.down

    def on_step(self, step):
        if step == "RUN":
            for machine in self.down:
                self.ticks[machine] += 1

    def report(self):
        return [f"DOWNTIME {m.name} {self.downs[m]} {self.ticks[m]}" for m in self.sim.machines]
