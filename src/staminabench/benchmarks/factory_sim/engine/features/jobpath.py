"""Job paths: a JOB field with the machines (unit MACHINE) or the stations (STATION) of the START events of the job,
in order, joined by `+`, or `-` without one; by `repeats` ONCE, an item equal to the item before it is left out."""

from ..feature import Feature


class Jobpath(Feature):
    NAME = "jobpath"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.path = {}  # job -> the items of its START events

    def on_start(self, job, machine):
        item = machine.name if self.params["unit"] == "MACHINE" else machine.station
        self.path.setdefault(job, []).append(item)

    def job_fields(self, job):
        items = self.path.get(job, [])
        if self.params["repeats"] == "ONCE":
            items = [item for n, item in enumerate(items) if n == 0 or items[n - 1] != item]
        return ("+".join(items) or "-",)
