"""Setups (see engine/features/setups.py)."""

from staminabench.benchmarks.factory_sim.texts import ticks_text
from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange

FAMILIES = (1, 2, 3)


class SetupsDef(FeatureDef):
    NAME = "setups"
    TITLE = "Setups"
    ADDED = ("Jobs now belong to families, given by the new key `fam` of RELEASE commands, and a machine needs a setup "
             "when it starts a job of another family")

    def sample_params(self, spec, rnd):
        return {"ticks": rnd.randint(1, 3), "first": rnd.random() < 0.5}

    def param_changes(self, spec, p, rnd):
        new = rnd.choice([v for v in (1, 2, 3) if v != p["ticks"]])
        return [
            ParamChange("ticks", new, f"A setup now takes {ticks_text(new)} instead of {ticks_text(p['ticks'])}"),
            ParamChange("first", not p["first"], "A machine that has no family now needs no setup" if p["first"] else
                        "A machine that has no family now needs a setup too"),
        ]

    def section(self, spec, p):
        none = ("A machine that has no family needs a setup too, whatever the family of the job." if p["first"] else
                "A machine that has no family needs no setup: it takes the family of the job without a setup.")
        return ("Every job belongs to a family, a number from 1 to 3: the value of the key `fam` of its RELEASE "
                "command, or 1 when the command has no such key. The family of a machine is the family of the last "
                "job that started an operation on it, from that job's `START` event on; a machine that has not held a "
                "job yet has no family.\n\n"
                "When a job starts its operation on a machine whose family is another family than that of the job, "
                f"the machine needs a setup. {none} When the machine needs one, the simulator writes `SETUP <machine> "
                f"<family>` right after the `START` event, with the family of the job. The setup takes the first "
                f"{ticks_text(p['ticks'])} of run steps in which the machine holds the job and no rule of another "
                "section that comes before this one keeps the job from being processed: in each of them the machine "
                "is set up instead of processing the job, so that the ticks left of the operation of the job, its "
                "work time and the busy time of the machine stay as they are. When the job leaves the machine before "
                "the setup is done, the rest of the setup is lost; the machine keeps the family of the job.")

    def release_keys(self, spec, p):
        return [("fam=<family>", "The value of `fam` is a family, a number from 1 to 3.")]

    def events(self, spec, p):
        return [Event("SETUP", "machine, family", "The machine began a setup for the family.")]

    def report_lines(self, spec, p):
        return ["A line per machine, in machine order: `SETUPS <machine> <family> <setups>`, where family is the "
                "family of the machine at the end, or `-` when it has none, and setups is the number of `SETUP` "
                "events on it."]

    def release_fields(self, gen, p, name, focus):
        if gen.chance(0.95 if focus else 0.75):
            return [f"fam={gen.rnd.choice(FAMILIES)}"]
        return []
