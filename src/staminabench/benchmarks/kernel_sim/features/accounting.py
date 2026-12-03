"""Accounting (see engine/features/accounting.py)."""

from staminabench.benchmarks.kernel_sim.engine.features.accounting import USERS
from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange

EMPTIES = ("SHOW", "HIDE")
CHILDREN = ("PARENT", "ZERO")


def child_text(child: str) -> str:
    if child == "PARENT":
        return "belongs to the user of the process whose F instruction created it"
    return "belongs to user 0, whatever the user of the process whose F instruction created it"


class AccountingDef(FeatureDef):
    NAME = "accounting"
    TITLE = "Accounting"
    ADDED = ("Processes now belong to users, given by the new SPAWN key `user`, and the report sums up the processes "
             "of every user")

    def sample_params(self, spec, rnd):
        return {"empty": rnd.choice(EMPTIES), "child": rnd.choice(CHILDREN)}

    def param_changes(self, spec, p, rnd):
        empty = ParamChange("empty", "HIDE", "The report now has an accounting line only for the users that have "
                                             "processes") if p["empty"] == "SHOW" else ParamChange(
            "empty", "SHOW", "The report now has an accounting line for every user, also one without processes")
        if not spec.has("fork"):
            return [empty]
        child = "ZERO" if p["child"] == "PARENT" else "PARENT"
        return [empty, ParamChange("child", child, f"A child process now {child_text(child)}")]

    def section(self, spec, p):
        child = f" A child process {child_text(p['child'])}." if spec.has("fork") else ""
        return (f"Every process belongs to a user, a number from 0 to {USERS - 1}. A process that a SPAWN command "
                "creates belongs to the user of the key `user` of the command, or to user 0 when the command has no "
                f"such key.{child} A process belongs to the same user from its creation on, also after it has "
                "terminated.\n\n"
                "The account of a user sums up the processes that belong to it: those that have been created, in "
                "whatever state they are at the end, terminated or not, also those that never entered the ready "
                "queue.")

    def spawn_keys(self, spec, p):
        return [("user=<user>", f"In the key `user`, the user is a number from 1 to {USERS - 1}.")]

    def proc_fields(self, spec, p):
        return ["user is the user that the process belongs to (see Accounting)"]

    def report_lines(self, spec, p):
        which = (f"A line per user, from 0 to {USERS - 1}, in ascending order, also for a user to which no process "
                 "belongs" if p["empty"] == "SHOW" else
                 "A line per user to which at least one process belongs, in ascending order of user")
        return [f"{which}: `USER <user> <procs> <cpu> <ready> <terminated>`, where procs is the number of processes "
                "that belong to the user, cpu and ready are the totals of their CPU times and of their ready times, "
                "and terminated is the number of them that have terminated (see Accounting)."]

    def spawn_fields(self, gen, p, name, focus):
        if gen.chance(0.85 if focus else 0.6):
            return [f"user={gen.rnd.randint(1, USERS - 1)}"]
        return []
