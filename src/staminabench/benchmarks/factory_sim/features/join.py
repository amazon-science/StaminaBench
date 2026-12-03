"""Joining (see engine/features/join.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange

LATES = ("NONE", "RAISE", "TOP")
LATE_NOW = {"NONE": "keeps its effective priority", "RAISE": "has its effective priority raised by 1 level",
            "TOP": "has the most urgent effective priority"}
LATE_BEFORE = {"NONE": "keeping it", "RAISE": "having it raised by 1 level", "TOP": "having the most urgent one"}


def late_rule(spec, p) -> str:
    if p["late"] == "RAISE":
        return "The effective priority of a late lot (see Joining) is raised by 1 level."
    most = "9" if spec.urgent == "HIGH" else "1"
    return f"The effective priority of a late lot (see Joining) is the most urgent priority, {most}."


def held_fixtures(route, start, end):
    """The fixture types that a job takes after route[start] and still holds after route[end]."""
    held = set()
    for token in route[start:end + 1]:
        if token[0] == "F":
            held.add(token[1:])
        elif token[0] == "R":
            held.discard(token[1:])
    return held


class JoinDef(FeatureDef):
    NAME = "join"
    TITLE = "Joining"
    REQUIRES = ("split",)
    ADDED = "The lots of a split can now join again with the new step J"

    def sample_params(self, spec, rnd):
        return {"late": rnd.choice(LATES)}

    def param_changes(self, spec, p, rnd):
        return [ParamChange("late", new, f"A lot that other lots wait for at a J step now {LATE_NOW[new]}, instead "
                                         f"of {LATE_BEFORE[p['late']]}")
                for new in LATES if new != p["late"]]

    def section(self, spec, p):
        replacement = (" A replacement (see Replacement) starts with an empty list: it is a lot of no split of the job "
                       "that it replaces." if spec.has("replace") else "")
        paragraphs = [
            "A step `J` joins the lots of a split. The lots of a split are the job that took its S step and the "
            "children that this step created (see Splitting). A split is open from its S step until it joins. Every "
            "job has a list of open splits, in the order in which it took part in them: when a job takes an S step, "
            "the new split goes to the end of its list, and a child starts with a list that holds only the split "
            "that created it, without the open splits of its job." + replacement + " When a split joins, it leaves "
            "the lists of all its lots at once, before any lot merges into another (see below): so the clean-up of a "
            "lot that merges never finds that split in a list and never makes it join a second time.",
            "When a job takes a step `J` and its list of open splits is empty, the step does nothing, and the job goes "
            "on with its route. Otherwise the step is for the last split of its list. When every other lot of that "
            "split that has not terminated waits at J for that split, the split joins at once; so does a split whose "
            "other lots have all terminated. Otherwise the job waits at J for that split: the simulator writes `WAIT "
            "<job> JOIN`, and the job waits until the split joins.",
            "When a split joins, the lot that goes on is the first lot of the split that has not terminated, in the "
            "order in which the lots were created: the job that took the S step, or, when it has terminated, its "
            "first child of that step that has not terminated. Every other lot of the split that has not terminated "
            "merges into it, one after another in the order in which they were created: the simulator writes "
            "`MERGED <lot>`, the lot terminates in the state `MERGED`, and its wait at J, if it waited there, ends "
            "without a wakeup; its whole clean-up (see Termination) happens before the next lot merges. Then the lot "
            "that goes on goes on: when it waited at J, its wait ends, and it wakes (see Jobs); when it is the job "
            "that took the J step, it goes on with its route at once. A job that merges at its own J step does not "
            "go on.",
            "A child can take S steps of its own. It is then a lot of several open splits, and as a J step is for "
            "the last split of its list, a lot joins its own splits before the split that created it. For example, "
            "a job `kor` with the route `A1,S2,B1,S2,C1,J,A1,J,B1` creates `kor.1`, with the route "
            "`B1,S2,C1,J,A1,J,B1`, at its first S step, and `kor.2`, with the route `C1,J,A1,J,B1`, at its second S "
            "step; `kor.1` creates `kor.1.1` at its own S step. At their first J steps, `kor.2` merges into `kor` "
            "and `kor.1.1` into `kor.1`, and at their second J steps, `kor.1` merges into `kor`. The second J step "
            "of a lot whose list of open splits is empty by then does nothing.",
        ]
        if p["late"] != "NONE":
            paragraphs.append(
                "A lot is late while another lot of one of its open splits waits at J for that split and the lot "
                "itself does not wait at J for that split. A lot that has terminated waits at J for no split, also in "
                "its clean-up before the step in which it no longer waits there (see Termination): it makes no other "
                "lot late. A lot can be late in any state that is not terminated, for "
                "example while it waits at J for another split of its list. Its effective priority changes while it "
                "is late (see Jobs).")
        return "\n\n".join(paragraphs)

    def events(self, spec, p):
        return [Event("MERGED", "job", "The job merged into another lot of its split at a join and terminated.")]

    def wait_reasons(self, spec, p):
        return [("JOIN", "a J step")]

    def states(self, spec, p):
        return [("MERGED", "it merged into another lot of its split (see Joining)")]

    def steps(self, spec, p):
        return ["`J`: join, a step without a number. The job waits for the other lots of its last open split, and "
                "then one of them goes on and the others merge into it (see Joining)."]

    def priority_rule(self, spec, p):
        return None if p["late"] == "NONE" else late_rule(spec, p)

    def termination(self, spec, p):
        return ["When the job waits at J for a split, it no longer waits there. Then, for each split of its list of "
                "open splits, from the last one to the first: when the split has a lot that has not terminated, and "
                "every lot of the split that has not terminated waits at J for it, the split joins (see Joining)."]

    def shape_route(self, gen, p, route, focus):
        if not any(token[0] == "S" for token in route):
            if not gen.chance(0.8 if focus else 0.3):
                return route
            route = gen.insert(route, gen.rnd.choice(gen.gaps(route)), f"S{gen.rnd.choice((2, 2, 3))}")
        first = min(i for i, token in enumerate(route) if token[0] == "S")
        splits = sum(token[0] == "S" for token in route)
        for _ in range(splits if focus else 1):
            if not gen.chance(0.9 if focus else 0.6):
                continue
            last = max(i for i, token in enumerate(route) if token[0] in "SJ")
            # A J step where the job still holds a fixture that it took after its first S step would often wait for
            # a lot that waits for that fixture.
            gaps = [i for i in gen.gaps(route) if i > last and not held_fixtures(route, first, i)]
            if gaps:
                route = gen.insert(route, gen.rnd.choice(gaps), "J")
        return route
