"""Service levels (see engine/features/sla.py)."""

from staminabench.benchmarks.warehouse_sim.engine.features.sla import sla_limits
from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import ticks_text

CLOCKS = ("SPAN", "WAIT")
TIERS = ("FLAT", "PRIO")
EVENTS = ("YES", "NO")
LINE = "`SLA <prio> <limit> <met> <missed> <pending> <ended>`"


def limits_text(p) -> str:
    limits = sla_limits(p)
    if p["tiers"] == "FLAT":
        return f"{ticks_text(limits[1])} for every order, whatever its priority"
    return (f"{ticks_text(limits[1])} for priority 1, {ticks_text(limits[2])} for priority 2 and "
            f"{ticks_text(limits[3])} for priority 3")


def limit_text(spec, p) -> str:
    if p["tiers"] == "FLAT":
        text = f"The SLA limit of every order is {ticks_text(p['limit'])}, whatever its priority."
    else:
        text = ("The SLA limit of an order depends on the priority of its ORDER command, the value of its `prio`: "
                f"{limits_text(p)}.")
        if spec.has("aging"):
            text += " A promotion changes the priority of an order but not its SLA limit (see Aging)."
    if spec.has("credit") and spec.param("credit", "mode") == "REJECT":
        text += " A rejected order is not placed (see Credit): it has no SLA and counts in no line of this section."
    return text


def missed_text(p) -> str:
    if p["events"] == "YES":
        return (": the simulator writes `MISSED <order> <rest>`, where rest is the number of its units that it has "
                "not shipped yet, its units minus its shipped units at that moment.")
    return ". No event is written when an order misses its SLA."


def clock_text(spec, p) -> str:
    if p["clock"] == "SPAN":
        held = (" A `HELD` order has not terminated, so it misses its SLA at its deadline like an `OPEN` one."
                if spec.has("holds") else "")
        return ("The deadline of an order is the tick at which it was placed, the `at` of its ORDER command, plus its "
                "SLA limit. An order meets its SLA when it enters the state `SHIPPED` at its deadline or at an "
                "earlier tick, in any step of the tick. In the tally step of every tick t, at the point that Ticks "
                "gives, after the waits have grown, the simulator takes the orders that have not terminated and whose "
                "deadline is t, one after another in the order of their numbers, and each of them misses its SLA"
                + missed_text(p) + held + " An order whose deadline is the tick at which the simulation ends, or a "
                "later tick, never misses its SLA, as the tally step of that tick does not happen.")
    held = (" The wait of a `HELD` order does not grow (see Holds), so its held ticks do not count."
            if spec.has("holds") else "")
    return ("The wait of an order here is its wait as its ORDER line of the report gives it: the number of tally steps "
            "in which it was `OPEN` with a need of 1 or more. An order misses its SLA when its wait becomes larger "
            "than its SLA limit. In the tally step of every tick, at the point that Ticks gives, after the waits have "
            "grown, the simulator takes the orders that have not terminated, that have not missed their SLA and whose "
            "wait is larger than their SLA limit, one after another in the order of their numbers, and each of them "
            "misses its SLA" + missed_text(p) + " An order meets its SLA when it enters the state `SHIPPED`, in any "
            "step of any tick, before it misses it. Only the tally steps that grow its wait bring an order closer to "
            "missing its SLA: an order that needs no unit does not miss it while its units are allocated or picked."
            + held)


def end_text(spec, p) -> str:
    text = ("An order that misses its SLA has missed it for the rest of the run, also when it ships all its units "
            "later. An order that terminates in a state other than `SHIPPED` before it misses its SLA has ended: it "
            "never meets or misses its SLA.")
    if spec.has("cancel"):
        text += " An order that is cancelled before it misses its SLA has ended (see Cancellations)."
    if spec.has("amend"):
        text += (" An order that an amend leaves with every unit shipped enters the state `SHIPPED` in the commands "
                 "step (see Amendments), and it meets its SLA when it has not missed it before.")
    if spec.has("due") and spec.param("due", "late") == "CLOSE":
        text += (" A late order that closes in the tally step of tick t (see Due ticks) closes before the orders are "
                 "taken in that tally step: when it has not missed its SLA before, it meets its SLA when it enters "
                 "the state `SHIPPED`, and it has ended when it enters the state `CLOSED`.")
    if spec.has("shortship"):
        text += (" Lines are shorted in the tally step before the orders are taken there (see Shorting): an order "
                 "that its cuts leave with every unit shipped enters the state `SHIPPED` there, and it meets its SLA "
                 "when it has not missed it before, and an order that its cuts close has ended.")
    return text


class SlaDef(FeatureDef):
    NAME = "sla"
    TITLE = "Service levels"
    ADDED = ("Orders now have a service level: the report counts the orders that ship all their units within their "
             "SLA limit")

    def sample_params(self, spec, rnd):
        return {"limit": rnd.randint(6, 15), "clock": rnd.choice(CLOCKS), "tiers": rnd.choice(TIERS),
                "events": rnd.choice(EVENTS)}

    def param_changes(self, spec, p, rnd):
        limit = rnd.choice([v for v in range(6, 16) if v != p["limit"]])
        clock = "WAIT" if p["clock"] == "SPAN" else "SPAN"
        tiers = "PRIO" if p["tiers"] == "FLAT" else "FLAT"
        events = "NO" if p["events"] == "YES" else "YES"
        new = dict(p, limit=limit)
        return [
            ParamChange("limit", limit, f"The SLA limits are now {limits_text(new)}, instead of {limits_text(p)}"),
            ParamChange("clock", clock,
                        "An order now misses its SLA when its wait becomes larger than its SLA limit, instead of "
                        "when it has not shipped all its units by its deadline" if clock == "WAIT" else
                        "An order now misses its SLA when it has not shipped all its units by its deadline, instead "
                        "of when its wait becomes larger than its SLA limit"),
            ParamChange("tiers", tiers,
                        "The SLA limit of an order now depends on the priority of its ORDER command"
                        if tiers == "PRIO" else
                        "The SLA limit of an order now ignores its priority: every order has the same limit"),
            ParamChange("events", events,
                        "Missed SLAs now write `MISSED <order> <rest>` events" if events == "YES" else
                        "Missed SLAs now write no event"),
        ]

    def section(self, spec, p):
        return "\n\n".join([
            "Every order that is placed, with a `PLACED` event, has a service level, its SLA: it should ship all its "
            "units within a number of ticks, its SLA limit. " + limit_text(spec, p),
            clock_text(spec, p) + " " + end_text(spec, p),
            f"The report has a line per priority, for the priorities 1, 2 and 3 in this order, {LINE}, also for a "
            "priority that no placed order has. It counts the placed orders whose ORDER command has that priority: "
            "limit is their SLA limit, met is the number of them that met their SLA, missed the number of them that "
            "missed it, ended the number of them that ended, and pending the number of the others, which at the end "
            "have not terminated and have not missed their SLA. Every placed order counts in exactly one of these "
            "lines, and in exactly one of its four counts.",
        ])

    def events(self, spec, p):
        if p["events"] == "YES":
            return [Event("MISSED", "order, rest", "The order missed its SLA; rest is the number of its units that it "
                                                   "has not shipped (see Service levels).")]
        return []

    def step_notes(self, spec, p):
        return {"TALLY": ["Then the orders that miss their SLA at tick t miss it (see Service levels)."]}

    def report_lines(self, spec, p):
        return [f"The service lines {LINE}, one per priority 1, 2 and 3, in this order (see Service levels)."]
