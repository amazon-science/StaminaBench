"""Replacement (see engine/features/replace.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.inspection import InspectionDef
from staminabench.benchmarks.factory_sim.features.split import first_move_rules
from staminabench.benchmarks.factory_sim.texts import and_list

ROUTES = ("WHOLE", "REST")
QUEUES = ("HEAD", "TAIL")


def replaced_states(spec) -> str:
    """The states SCRAPPED and CANCELLED, those that a feature of `spec` has, or both when none has them."""
    # not at import time: the registry imports this module
    from staminabench.benchmarks.factory_sim.features import active
    known = {state for d, p in active(spec) for state, _ in d.states(spec, p)}
    states = [s for s in ("SCRAPPED", "CANCELLED") if s in known]
    return " or ".join(f"`{s}`" for s in states or ["SCRAPPED", "CANCELLED"])


def route_text(route: str) -> str:
    return "the whole route of the job" if route == "WHOLE" else "the rest of the route of the job"


def quantity_rule(spec) -> str:
    """The sentence on the quantity of a replacement, when lot sizes are on."""
    if not spec.has("lotsize"):
        return ""
    steps = "S steps or joins" if spec.has("join") else "S steps" if spec.has("split") else ""
    changed = f", also when {steps} have changed that quantity since the job was created" if steps else ""
    return f" It starts with the quantity that the job has when it terminates (see Lot sizes){changed}."


def scraps_or_cancels(spec) -> bool:
    """Whether a feature of `spec` can end a job in the state SCRAPPED or CANCELLED: cancel, inspection, or qtime
    when it scraps."""
    return (spec.has("cancel") or spec.has("inspection")
            or (spec.has("qtime") and spec.param("qtime", "mode") == "SCRAP"))


class ReplaceDef(FeatureDef):
    NAME = "replace"
    TITLE = "Replacement"
    ADDED = "A job that is scrapped or cancelled is now replaced by a new job"

    def available(self, spec):
        return scraps_or_cancels(spec)

    def sample_params(self, spec, rnd):
        return {"route": rnd.choice(ROUTES), "queue": rnd.choice(QUEUES)}

    def param_changes(self, spec, p, rnd):
        route = "REST" if p["route"] == "WHOLE" else "WHOLE"
        queue = "TAIL" if p["queue"] == "HEAD" else "HEAD"
        return [
            ParamChange("route", route, f"A replacement now gets {route_text(route)} it replaces, instead of "
                                        f"{route_text(p['route'])}"),
            ParamChange("queue", queue, f"A replacement now enters its first queue at its {queue.lower()}, instead "
                                        f"of its {p['queue'].lower()}"),
        ]

    def route_rule(self, spec, p) -> str:
        if p["route"] == "WHOLE":
            reroute = (" REROUTE commands do not change the route with which a job was created."
                       if spec.has("reroute") else "")
            return ("Its route is the whole route of the job: the route with which the job was created, from its "
                    f"first step on, whatever steps the job took.{reroute}")
        from staminabench.benchmarks.factory_sim.describe import moves_take_time  # describe imports the features
        vehicle = " or for a vehicle (`WAIT <job> VEHICLE`)" if spec.has("transport") else ""
        moving = (f", and that of a job that terminated while it waited for a move (`WAIT <job> MOVE`){vehicle} is "
                  "the operation whose station it moved to" if moves_take_time(spec) else "")
        cancel, maxflow = spec.params("cancel"), spec.params("maxflow")
        pending_cancel = bool(cancel) and cancel["mode"] == "AFTER"
        pending_expiry = bool(maxflow) and maxflow["mode"] == "AFTER"
        because = ((["its cancel was pending (see Cancelling)"] if pending_cancel else [])
                   + (["it had expired (see Maximum flow time)"] if pending_expiry else []))
        such = ((["whose cancel is pending"] if pending_cancel else [])
                + (["that has expired"] if pending_expiry else []))
        pending = (" The next operation of a job that was cancelled as it left its machine, because "
                   f"{and_list(because, 'or')}, is the operation that it was on the machine for, also when it had "
                   f"ended that operation: so a job on a machine {and_list(such, 'or')} is cancelled when it ends "
                   "the last operation of its route, instead of finishing its route, and it is replaced."
                   if because else "")
        held = (" The next operation of a job in the state `HELD` that would enter the queue of the station of its "
                "operation if it were freed (see Hold) is that operation." if spec.has("hold") else "")
        if spec.has("buffers"):
            held += (" The next operation of a job that terminated in the state `BLOCKED` is the operation whose "
                     "station it was blocked for (see Buffers).")
        inspected = (" A job that was scrapped by an inspection has taken its Q step, so that its next operation is "
                     "the one after that Q step." if spec.has("inspection") else "")
        alternate = ""
        if spec.has("alternates"):
            alternate = (" When the job moved to a station for its next operation, that operation is an operation at "
                         "the station that the job moved to for it the last time, which is an alternate when that move "
                         "went to an alternate (see Alternates)")
            alternate += (", and in the route of the replacement it has as many ticks as its step gives: the "
                          "replacement gets 1 more tick only when its own move goes to an alternate."
                          if spec.param("alternates", "extra") else ".")
        tool = (" The route of the replacement begins with the next operation of the job, without the step right "
                "before it in the route of the job: when that step is `T<k>`, the first operation of the replacement "
                "needs no tool (see Tooling)." if spec.has("tooling") else "")
        return ("Its route is the rest of the route of the job: the next operation of the job, followed by every "
                "step that comes after that operation in the route of the job"
                + (", as REROUTE commands left it" if spec.has("reroute") else "") + ". The next operation "
                f"of a job that terminated in a queue or on a machine is its operation (see Routes){moving}."
                f"{pending}{held} "
                "For a job in any other state, the next operation is the first operation of its route after the steps "
                f"that it has taken.{inspected}{alternate}{tool} A job that has no next operation, as no operation is "
                "left in its route, is not replaced.")

    def section(self, spec, p):
        family = " It belongs to the family of the job (see Setups)." if spec.has("setups") else ""
        fixtures = " It holds no fixture when it is created." if spec.has("fixtures") else ""
        only = (" It is not restricted to the machines of a number (see Eligibility), whatever the restriction of the "
                "job." if spec.has("eligibility") else "")
        head = (" When it enters a queue for the first time, it goes to the head of that queue (see Queues)."
                if p["queue"] == "HEAD" else "")
        if head and spec.has("outsourcing"):
            head += (" When its first operation is outsourced (see Outsourcing), it enters no queue for that "
                     "operation, so that it goes to the head of the first queue that it enters later, for a later "
                     "operation.")
        released_only = ((["it is never deferred (see Cadence)"] if spec.has("cadence") else [])
                         + (["the WIP limit neither waitlists it nor counts it (see WIP limit)"] if spec.has("conwip")
                            else []))
        released = (" A replacement is not a job that a RELEASE command creates, so that the rules for those jobs do "
                    f"not apply to it: {and_list(released_only)}." if released_only else "")
        child = (" A child of an S step of a replacement (see Splitting) is not a replacement, so that it is replaced "
                 "like any other job." if spec.has("split") else "")
        states = replaced_states(spec)
        return "\n\n".join([
            f"A job that terminates in the state {states}, by any rule, is replaced by a new job, its replacement, "
            "unless the job is itself a replacement. The replacement is created at once, in the clean-up of the job "
            "(see Termination): the simulator writes `REPLACE <job> <replacement>`, and the replacement moves to the "
            "station of its first operation (see Routes). As it has not started an operation yet, its move takes no "
            f"time, so that it enters the queue of the station that it moves to at once.{first_move_rules(spec)}"
            f"{released} A replacement that terminates in the state {states} is not replaced.{child}",
            "The name of the replacement is the name of the job followed by the letter r: the replacement of `kor` "
            "is `korr`. The replacement gets the priority that the job had when it terminated, not its effective "
            f"priority.{family}{quantity_rule(spec)} {self.route_rule(spec, p)}",
            "The replacement takes over nothing else from the job: it is a new job, created at the tick of its "
            f"`REPLACE` event, after every job created before it.{fixtures}{only}{head}",
        ])

    def workload_notes(self, spec, p):
        return ["No RELEASE command has the name of another RELEASE command followed by the letter r (see "
                "Replacement)."]

    def events(self, spec, p):
        return [Event("REPLACE", "job, replacement", "The job, which terminated, was replaced by a new job, the "
                                                     "replacement.")]

    def head_entries(self, spec, p):
        if p["queue"] != "HEAD":
            return []
        return ["a replacement that enters a queue for the first time (see Replacement)"]

    def termination(self, spec, p):
        return [f"When the job terminated in the state {replaced_states(spec)} and is not a replacement, its "
                "replacement is created (see Replacement)."]

    def shape_route(self, gen, p, route, focus):
        """In focus: more Q steps, so that inspections scrap jobs."""
        if focus and gen.spec.has("inspection"):
            route = InspectionDef().shape_route(gen, gen.spec.params("inspection"), route, True)
        return route

    def extra_commands(self, gen, p, focus):
        """In focus: cancels of released jobs and of their replacements."""
        if not focus or not gen.spec.has("cancel"):
            return []
        commands = []
        for _ in range(gen.rnd.randint(1, 3)):
            tick, name, _, _ = gen.rnd.choice(gen.releases)
            if gen.chance(0.3):
                name += "r"
            t = tick + gen.rnd.randint(0, 20)
            commands.append((t, f"CANCEL at={t} name={name}"))
        return commands
