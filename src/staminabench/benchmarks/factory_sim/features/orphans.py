"""Orphans (see engine/features/orphans.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.split import split_routes

MODES = ("CANCEL", "ADOPT", "ALONE")
MODE_NOW = {"CANCEL": "are now cancelled", "ADOPT": "now get its parent as their parent",
            "ALONE": "now go on without a parent"}
MODE_BEFORE = {"CANCEL": "being cancelled", "ADOPT": "getting its parent", "ALONE": "going on without a parent"}


def cleanup_text(spec, p) -> str:
    each = "Each child of the job that has not terminated, one after another in the order in which they were created,"
    if p["mode"] == "CANCEL":
        machine = (" This holds for a child on a machine too, whatever the rules of Cancelling."
                   if spec.has("cancel") else "")
        return (f"{each} is cancelled: the simulator writes `CANCELLED <child>`, and the child terminates in the state "
                "`CANCELLED`. A queued child leaves its queue, a child on a machine leaves the machine, and the wait "
                f"of a waiting child ends without a wakeup.{machine}")
    if p["mode"] == "ADOPT":
        return (f"{each} is adopted: its parent becomes the parent of the job, and the simulator writes `ADOPT <child> "
                "<parent>` with that parent. When the job has no parent, the child has no parent any more, and the "
                "simulator writes `ADOPT <child> -`. The child goes on as before.")
    return (f"{each} loses its parent: the simulator writes `ORPHAN <child>`, and the child has no parent any more. "
            "The child goes on as before.")


class OrphansDef(FeatureDef):
    NAME = "orphans"
    TITLE = "Orphans"
    REQUIRES = ("split",)
    ADDED = ("The children of S steps now have parents, and a rule says what happens to them when their parent "
             "terminates")

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        return [ParamChange("mode", new, f"When a job terminates, its children that have not terminated "
                                         f"{MODE_NOW[new]}, instead of {MODE_BEFORE[p['mode']]}")
                for new in MODES if new != p["mode"]]

    def section(self, spec, p):
        paragraphs = [
            "Every job has a parent or none. A child that an S step creates has the job that created it as its "
            "parent (see Splitting); every other job has no parent when it is created. The children of a job are "
            "the jobs whose parent it is at that moment. "
            + ("The parent of a job never changes. " if p["mode"] == "CANCEL" else
               "The parent of a job changes only in the clean-up of the termination of its parent (see "
               "Termination). ")
            + "When a job terminates, for any reason, its children that have not terminated are "
            + {"CANCEL": "cancelled.", "ADOPT": "adopted by its parent, which can be none.",
               "ALONE": "left without a parent."}[p["mode"]],
        ]
        if p["mode"] == "CANCEL":
            paragraphs.append(
                "A cancelled child terminates, so its own children are cancelled in its clean-up, before the next "
                "child of the job. For example, when `kor` terminates while its children `kor.1` and `kor.2` and the "
                "child `kor.1.1` of `kor.1` have not terminated, the `CANCELLED` events of its clean-up come in this "
                "order: `kor.1`, `kor.1.1`, `kor.2`.")
        elif p["mode"] == "ADOPT":
            paragraphs.append(
                "So the children of a job that terminates become the children of its parent: when `kor.1`, a child of "
                "`kor`, terminates while its child `kor.1.1` has not terminated, the simulator writes `ADOPT kor.1.1 "
                "kor`, and when `kor` terminates later, the simulator writes `ADOPT kor.1.1 -`, as `kor` has no "
                "parent.")
        else:
            paragraphs.append(
                "Only the children of the terminated job lose their parent: when `kor` terminates, `kor.1` has no "
                "parent any more, while `kor.1.1`, a child of `kor.1`, keeps `kor.1` as its parent.")
        if spec.has("join"):
            joined = ("A lot that merges at a J step terminates too, so its children are handled in the same way. The "
                      "parent of a job does not change the lots of any split or the lists of open splits (see "
                      "Joining).")
            if p["mode"] == "CANCEL":
                joined += (" The clean-up of a terminated job makes its splits join (see Termination) before its "
                           "children are cancelled: a child that goes on at such a join wakes and goes on with its "
                           "route, and is then cancelled.")
            paragraphs.append(joined)
        return "\n\n".join(paragraphs)

    def events(self, spec, p):
        if p["mode"] == "CANCEL":
            return [Event("CANCELLED", "job", "The job was cancelled.")]
        if p["mode"] == "ADOPT":
            return [Event("ADOPT", "job, parent", "The parent of the job terminated, and the job got the parent of "
                                                  "that job as its parent, or `-` for none.")]
        return [Event("ORPHAN", "job", "The parent of the job terminated, and the job has no parent any more.")]

    def states(self, spec, p):
        return [("CANCELLED", "it was cancelled")] if p["mode"] == "CANCEL" else []

    def termination(self, spec, p):
        return [cleanup_text(spec, p)]

    def job_fields(self, spec, p):
        return ["parent is the name of the parent of the job at the end, or `-` when it has none (see Orphans)"]

    def shape_route(self, gen, p, route, focus):
        if focus and not any(token[0] == "S" for token in route) and gen.chance(0.8):
            route = gen.insert(route, gen.rnd.choice(gen.gaps(route)), f"S{gen.rnd.choice((2, 2, 3))}")
        return route

    def extra_commands(self, gen, p, focus):
        """With cancel on, a job of a split is now and then cancelled while its children go on."""
        if not focus or not gen.spec.has("cancel"):
            return []
        commands = []
        for tick, name in split_routes(gen):
            if gen.chance(0.4):
                at = tick + gen.rnd.randint(2, 10)
                commands.append((at, f"CANCEL at={at} name={name}"))
        return commands
