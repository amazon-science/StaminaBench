"""Eligibility: the RELEASE key `only=<k>` restricts a job to the machines of number k, at every station."""

from ..feature import Feature


class Eligibility(Feature):
    NAME = "eligibility"
    RELEASE_KEYS = ("only",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.only = {}  # job -> machine number; only jobs that RELEASE commands created with the key have one

    def on_release(self, job, fields):
        if "only" in fields:
            self.only[job] = int(fields["only"])

    def can_start(self, job, machine):
        k = self.only.get(job)
        if k is None:
            return True
        count = len(self.sim.station_machines(machine.station))
        if k <= count:
            return machine.number == k
        return self.params["missing"] == "ANY" or machine.number == count
