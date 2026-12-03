"""Precedence (see engine/features/precedence.py)."""

from staminabench.benchmarks.factory_sim.engine.core_names import FEATURE_TERMINALS
from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import and_list

ENDS = ("ANY", "DONE")  # any termination of the predecessor ends the wait, or only DONE (else the waiters are cancelled)
ORDERS = ("FIFO", "PRIORITY")


def order_text(p) -> str:
    if p["order"] == "FIFO":
        return "in the order in which they began to wait for it"
    return ("the most urgent first: the job handled next is the most urgent of the jobs that still wait for it, by its "
            "effective priority at that moment (see Jobs), and among equally urgent ones the one that began to wait "
            "first")


def order_summary(order: str) -> str:
    return {"FIFO": "in the order in which they began to wait", "PRIORITY": "the most urgent first"}[order]


def other_states(spec) -> str:
    """The terminal states other than DONE that the features of `spec` have, such as `CANCELLED` or `MERGED`."""
    # not at import time: the registry imports this module
    from staminabench.benchmarks.factory_sim.features import active
    known = {state for d, p in active(spec) for state, _ in d.states(spec, p)}
    states = [f"`{s}`" for s in FEATURE_TERMINALS if s in known]
    return f", such as {and_list(states, 'or')}" if states else ""


def release_moment(spec, cases=()) -> str:
    """When a job that a RELEASE command creates is about to move to the station of its first operation for the
    first time, after the features before this one that hold new jobs back; `cases` are the moments of later
    features, which come first."""
    cases = list(cases) + [case for case, on in (
        ("when it was waitlisted (see WIP limit), right after its `ADMIT` event", spec.has("conwip")),
        ("when it was deferred (see Cadence), right after its `LAUNCH` event", spec.has("cadence"))) if on]
    if not cases:
        return "right after its `RELEASE` event"
    return "; otherwise, ".join(cases) + "; otherwise, right after its `RELEASE` event"


class PrecedenceDef(FeatureDef):
    NAME = "precedence"
    TITLE = "Precedence"
    ADDED = ("A RELEASE command can now name, with the new key `after`, a job that must terminate before the new job "
             "moves to the station of its first operation")

    def sample_params(self, spec, rnd):
        return {"ends": rnd.choice(ENDS), "order": rnd.choice(ORDERS)}

    def param_changes(self, spec, p, rnd):
        if p["ends"] == "ANY":
            ends = ParamChange("ends", "DONE", "A job whose predecessor terminates in a state other than `DONE` is now "
                                               "cancelled, instead of going on")
        else:
            ends = ParamChange("ends", "ANY", "A job whose predecessor terminates in a state other than `DONE` now goes "
                                              "on, instead of being cancelled")
        new = "PRIORITY" if p["order"] == "FIFO" else "FIFO"
        order = ParamChange("order", new, f"When a predecessor terminates, the jobs that wait for it now go on "
                                          f"{order_summary(new)}, instead of {order_summary(p['order'])}")
        return [ends, order]

    def section(self, spec, p):
        done = p["ends"] == "DONE"
        cancelled = "the simulator writes `CANCELLED <job>`, and the job terminates in the state `CANCELLED`"
        # What a job that does not wait, or no longer waits, does next.
        moves = ("it reaches the pallets at once, where it takes a pallet and moves to the station of its first "
                 "operation, or waits for a pallet (see Pallets)"
                 if spec.has("pallets") else "it moves to the station of its first operation (see Routes)")
        others = ((["a child of an S step (see Splitting)"] if spec.has("split") else [])
                  + (["a replacement (see Replacement)"] if spec.has("replace") else []))
        none = (f" Only jobs that RELEASE commands create have predecessors: {and_list(others, 'or')} has none, "
                "whatever the job it comes from." if others else "")
        intro = ("The key `after` of a RELEASE command names the predecessor of its job: the job of that name. A job "
                 "with a predecessor moves to the station of its first operation only once its predecessor has "
                 f"terminated{' in the state `DONE`' if done else ''}; until then, it waits for it.{none} Every job "
                 "has an after time, 0 when it is created: the number of run steps in which it waited for its "
                 "predecessor (see Ticks).")
        if done:
            terminated = ("- When its predecessor has terminated in the state `DONE`, the job does not wait: "
                          f"{moves}. When its predecessor has terminated in any "
                          f"other state{other_states(spec)}, the job is cancelled at once instead, without moving to a "
                          f"station: {cancelled}.")
        else:
            terminated = f"- When its predecessor has terminated, in whatever state, the job does not wait: {moves}."
        check = "\n".join([
            "A job with the key `after` reaches the precedence check when it is about to move to the station of its "
            f"first operation for the first time: {release_moment(spec)}. A job that is in the clean-up of its "
            "termination has terminated (see Termination). At the check:",
            "",
            f"- When no job of the name of its predecessor has been created yet, the job does not wait: {moves}. It "
            "never waits for a job of that name, also when such a job is created later.",
            terminated,
            "- Otherwise its predecessor has not terminated, and the job waits for it: the simulator writes `WAIT "
            "<job> AFTER`, and the job waits until its predecessor terminates.",
        ])
        wakes = f"the wait of each ends, so that it wakes (see Jobs) and goes on with its route: {moves}"
        if done:
            ends = (f"When the predecessor terminated in the state `DONE`, {wakes}. When it terminated in any other "
                    "state, each is cancelled instead: the simulator writes `CANCELLED <job>`, the job terminates in the "
                    "state `CANCELLED`, and its wait ends without a wakeup. A job that is "
                    "cancelled in this way terminates, so the jobs that wait for it are cancelled in its clean-up, "
                    "before the next job that waited for the predecessor is handled.")
        else:
            ends = wakes[0].upper() + wakes[1:] + "."
        go_on = (f"When a job terminates, for any reason, the jobs that wait for it are handled in its clean-up (see "
                 f"Termination), one after another, {order_text(p)}. {ends} The next job is handled only when "
                 "everything that the previous one set off has happened, and a job that terminated in between no "
                 "longer waits and is skipped. A job whose own clean-up sets off the termination of its predecessor, "
                 "before the step of that clean-up in which it no longer waits for it (see Termination), has "
                 "terminated too: it no longer waits and is skipped in the same way.")
        if done and spec.has("conwip") and (spec.has("cancel") or spec.has("maxflow")):
            go_on += (" For example, a job that waits for its predecessor and is cancelled leaves the factory in its "
                      "clean-up before that step, and the waitlisted jobs are admitted (see WIP limit): when its "
                      "predecessor is admitted then and is cancelled at its precedence check, the job is skipped in "
                      "the clean-up of its predecessor.")
        notes = []
        if spec.has("hold"):
            notes.append("Being held does not change these rules: a held job reaches the precedence check and waits "
                         "for its predecessor as any other job, and its wait ends as above (see Hold).")
        if spec.has("cancel") or spec.has("maxflow"):
            ways = ((["a CANCEL command (see Cancelling)"] if spec.has("cancel") else [])
                    + (["an expiry (see Maximum flow time)"] if spec.has("maxflow") else []))
            notes.append(f"A job that waits for its predecessor is cancelled by {and_list(ways, 'or')} as any other "
                         "waiting job, and it then no longer waits.")
        if spec.has("replace"):
            notes.append("The predecessor of a job is the job of that name only: a job never waits for the "
                         "replacement of its predecessor (see Replacement).")
        if spec.has("orphans") and spec.param("orphans", "mode") == "CANCEL":
            notes.append("A child of an S step that is cancelled in the clean-up of its parent (see Orphans) "
                         "terminates as any job: the jobs that wait for it are handled in its own clean-up, which comes "
                         "at once.")
        if spec.has("fixinherit"):
            notes.append("A job that waits for its predecessor does not wait for it in the sense of Fixture "
                         "inheritance.")
        return "\n\n".join([intro, check, go_on] + ([" ".join(notes)] if notes else []))

    def release_keys(self, spec, p):
        names = ((["the name of a child of an S step (see Splitting)"] if spec.has("split") else [])
                 + (["the name of a replacement (see Replacement)"] if spec.has("replace") else []))
        also = f", and it can be {and_list(names, 'or')}" if names else ""
        return [("after=<job>", "The value of `after` is a job name, never the name of the job of the command itself. "
                                "It can be the name of a job that is created later or a name that no job ever has"
                                f"{also}.")]

    def events(self, spec, p):
        return [Event("CANCELLED", "job", "The job was cancelled.")] if p["ends"] == "DONE" else []

    def states(self, spec, p):
        return [("CANCELLED", "it was cancelled")] if p["ends"] == "DONE" else []

    def wait_reasons(self, spec, p):
        return [("AFTER", "a wait for the predecessor of the job (see Precedence)")]

    def step_notes(self, spec, p):
        return {"COMMANDS": ["Before a job that a RELEASE command creates moves to the station of its first "
                             "operation, it can wait for its predecessor (see Precedence)."],
                "RUN": ["Every job that waits for its predecessor waits for tick t: its after time grows by 1 (see "
                        "Precedence)."]}

    def termination(self, spec, p):
        cancel = " or are cancelled" if p["ends"] == "DONE" else ""
        return ["When the job waits for its predecessor, it no longer waits for it. Then the jobs that wait for the "
                f"job as their predecessor go on{cancel}, one after another (see Precedence)."]

    def job_fields(self, spec, p):
        return ["after is the after time of the job (see Precedence)"]

    def release_fields(self, gen, p, name, focus):
        earlier = [n for _, n, _, _ in gen.releases if n != name]  # gen.releases already holds this job
        if not earlier or not gen.chance(0.6 if focus else 0.2):
            return []
        r = gen.rnd.random()
        if r < 0.06:
            target = gen.new_name()  # a name that no job has
        elif r < 0.16 and gen.spec.has("split"):
            target = f"{gen.rnd.choice(earlier)}.1"
        elif r < 0.22 and gen.spec.has("replace"):
            target = f"{gen.rnd.choice(earlier)}r"
        elif focus and gen.chance(0.5):
            target = gen.rnd.choice(earlier[:2])  # often a predecessor that other jobs have too
        else:
            target = gen.rnd.choice(earlier)
        return [f"after={target}"]

    def extra_commands(self, gen, p, focus):
        """In focus, with cancel on: a cancel of one of the first jobs, which are often predecessors."""
        if not focus or not gen.spec.has("cancel") or not gen.chance(0.6):
            return []
        tick, name, _, _ = gen.rnd.choice(gen.releases[:2])
        at = tick + gen.rnd.randint(0, 6)
        return [(at, f"CANCEL at={at} name={name}")]
