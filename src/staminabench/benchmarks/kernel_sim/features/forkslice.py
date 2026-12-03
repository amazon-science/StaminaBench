"""Time slices of children (see engine/features/forkslice.py)."""

from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange

DIVISORS = (1, 2, 3)


def share_text(d: int) -> str:
    if d == 1:
        return "r ticks, all of them"
    return f"⌈r / {d}⌉ ticks, {'half' if d == 2 else 'a third'} of r rounded up"


def share_summary(d: int) -> str:
    return {1: "all the ticks left", 2: "half of the ticks left, rounded up",
            3: "a third of the ticks left, rounded up"}[d]


LATER = (("slices", "Time slices by priority"), ("slicegrow", "Growing time slices"),
         ("dynslice", "Load-dependent time slices"))  # the sections whose rules of the slice length apply after it


def slice_sections(spec) -> str:
    """The sections that give the length of a time slice, for the `see` of the parent's s."""
    from staminabench.benchmarks.kernel_sim.describe import and_list
    titles = ["Scheduling policy"] + [title for name, title in LATER if spec.has(name)] + (
        ["Multilevel feedback queue"] if spec.has("mlfq") else [])
    return and_list(titles)


def later_text(spec) -> str:
    """How the rules of the later slice sections apply to the first time slice of a child, or ''."""
    from staminabench.benchmarks.kernel_sim.describe import and_list
    later = [title for name, title in LATER if spec.has(name)]
    if not later:
        return ""
    text = (f" The rules of {and_list(later)} apply to that time slice as to any other, with the share in place of "
            "the time slice that the Scheduling policy section gives" + (": in Time slices by priority, the share is "
                                                                       "s." if spec.has("slices") else "."))
    if spec.has("dynslice"):
        if spec.param("dynslice", "mode") == "REPLACE":
            text += (" Under Load-dependent time slices the load slice takes the place of that length at every "
                     "check, so the share does not change the length of the first time slice of the child.")
        else:
            text += " Under Load-dependent time slices the load slice caps that length at every check."
    return text


class ForksliceDef(FeatureDef):
    NAME = "forkslice"
    TITLE = "Time slices of children"
    REQUIRES = ("fork",)
    ADDED = "A child that an F instruction creates now takes part of the time slice of the process that created it"

    def available(self, spec):
        return super().available(spec) and spec.sliced()

    def sample_params(self, spec, rnd):
        return {"divisor": rnd.choice(DIVISORS), "pays": rnd.random() < 0.7}

    def param_changes(self, spec, p, rnd):
        if not spec.sliced():
            return []
        changes = [ParamChange("divisor", d, f"The share of a new child in the time slice of its parent is now "
                                             f"{share_summary(d)}, instead of {share_summary(p['divisor'])}")
                   for d in DIVISORS if d != p["divisor"]]
        if p["pays"]:
            changes.append(ParamChange("pays", False, "A process that creates a child now keeps all the ticks left of "
                                                      "its time slice, instead of giving the share of the child up"))
        else:
            changes.append(ParamChange("pays", True, "A process that creates a child now gives the share of the child "
                                                     "up from the ticks left of its time slice"))
        return changes

    def section(self, spec, p):
        s_rule = ("by the rules that the completion step uses when it checks the time slice (see "
                  f"{slice_sections(spec)})")
        load = (" With load-dependent time slices, the load n of that length is counted as for a check of the parent "
                "at that moment (see Load-dependent time slices), before the child enters the ready queue: the "
                "parent counts, and the child does not." if spec.has("dynslice") else "")
        if p["pays"]:
            parent = ("The number of ticks that the parent has run in its time slice grows by the share, so that "
                      "the parent has the share fewer ticks left. The parent goes on in its time slice with these "
                      "ticks: when they make a whole time slice, it expires in the same completion step (see Ticks).")
        else:
            parent = ("The time slice of the parent does not change: the ticks that it has run in it stay as they "
                      "were.")
        place = "the time slice that the Scheduling policy section gives for the child" + (
            ", under `MLFQ` the slice of its level, whatever its level is at the check" if spec.has("mlfq") else "")
        first = (f"A child with a share has it as the length of its first time slice, the time slice that it starts "
                 f"when it is dispatched for the first time: the share takes the place of {place}."
                 + later_text(spec) +
                 " The share is fixed when the child is created, and nothing that happens later changes it. The "
                 "child goes on with this length for as long as it goes on with its first time slice, also when it "
                 "keeps that time slice and goes on with it at a later dispatch (see Scheduling policy). From the "
                 "next time slice that it starts on, its time slices have the usual length. It starts that next "
                 "time slice at the first dispatch at which it does not go on with its first one. Until that "
                 "dispatch the share keeps its place in the length of the time slice of the child, also in the time "
                 "after the child blocked, expired or left its CPU in another way in its first time slice and before "
                 "it is dispatched again"
                 + (": the field slice of the Process table gives the length with the share then (see Process "
                    "table)." if spec.has("ps") else ".")
                 + (" A child that a STOP command finds `READY` before its first dispatch keeps its share: the time "
                    "slice that it starts at its first dispatch is its first time slice (see Stopping and "
                    "continuing)." if spec.has("stop") else ""))
        vfork = (" When the parent blocks at the F instruction (see Blocking fork), the child gets its share all the "
                 "same." if spec.has("vfork") else "")
        return "\n\n".join([
            "Under a scheduling policy with time slices, a child that an F instruction creates takes part of the time "
            "slice of the process that created it, its parent. Under a policy without time slices, nothing of this "
            "section happens.",
            "When the F instruction creates the child, the parent has r ticks left of its time slice: r = s − u, "
            f"where s is the length of the time slice of the parent at that moment, {s_rule}, and u is the number "
            f"of ticks that the parent has run in its time slice.{load} For a parent that goes on with a first time "
            "slice of its own that has a share, s is the length that this share gives. When r is 1 or more, the child "
            f"gets a share of {share_text(p['divisor'])}. When r is 0 or less, the child gets no share, and nothing "
            "more of this section happens.",
            parent + vfork,
            first,
        ])

    def shape_program(self, gen, p, prog, focus):
        if focus and gen.chance(0.8):
            prog = gen.insert(prog, gen.rnd.choice(gen.c_positions(prog)[:-1] or [0]), "F")
        return prog
