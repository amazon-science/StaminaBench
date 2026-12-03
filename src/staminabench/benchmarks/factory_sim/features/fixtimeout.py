"""Fixture timeouts (see engine/features/fixtimeout.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.fixtures import FixturesDef

MIN_TIMEOUT, MAX_TIMEOUT = 3, 8
MODES = ("WAKE", "SCRAP")
ORDERS = ("BEGUN", "FIRST", "LAST")
MODE_CHANGES = {
    "SCRAP": "A job whose wait for a fixture times out is now scrapped, instead of going on with its route without the "
             "fixture",
    "WAKE": "A job whose wait for a fixture times out now goes on with its route without the fixture, instead of being "
            "scrapped",
}


def order_text(order: str) -> str:
    if order == "BEGUN":
        return "among the other waits that end at the same tick, in the order in which the waits began"
    if order == "FIRST":
        return "before the other waits that end at the same tick"
    return "after the other waits that end at the same tick"


class FixtimeoutDef(FeatureDef):
    NAME = "fixtimeout"
    TITLE = "Fixture timeouts"
    REQUIRES = ("fixtures",)
    ADDED = "A job now waits for a fixture for a limited number of ticks, after which its wait times out"

    def sample_params(self, spec, rnd):
        return {"timeout": rnd.randint(MIN_TIMEOUT, MAX_TIMEOUT), "mode": rnd.choice(MODES),
                "order": rnd.choice(ORDERS)}

    def param_changes(self, spec, p, rnd):
        timeout = rnd.choice([v for v in range(MIN_TIMEOUT, MAX_TIMEOUT + 1)
                              if v != p["timeout"] and abs(v - p["timeout"]) <= 3])
        mode = "SCRAP" if p["mode"] == "WAKE" else "WAKE"
        order = rnd.choice([o for o in ORDERS if o != p["order"]])
        return [
            ParamChange("timeout", timeout, f"A job that waits for a fixture now waits at most {timeout} ticks "
                                            f"instead of {p['timeout']}"),
            ParamChange("mode", mode, MODE_CHANGES[mode]),
            ParamChange("order", order, f"The timeouts of waits for fixtures now take their turns in the wakeups step "
                                        f"{order_text(order)}, instead of {order_text(p['order'])}"),
        ]

    def section(self, spec, p):
        t = p["timeout"]
        if p["mode"] == "WAKE":
            after = ("Then its wait ends, so that it wakes (see Jobs). It does not hold a fixture of type k: it goes "
                     "on with its route without one (see Routes).")
        else:
            after = ("Then the job is scrapped instead of waking: the simulator writes `SCRAPPED <job>`, and the job "
                     "terminates in the state `SCRAPPED` (see Termination).")
        if spec.has("hold"):
            after += (" A held job (see Hold) times out as any other job, " +
                      ("and its wait ends while it is held: it does not wake, and it enters the state `HELD`."
                       if p["mode"] == "WAKE" else "and it is scrapped in the same way."))
        return (f"A job that waits for a fixture waits for it for at most {t} ticks. Let k be the type of the fixture "
                "and b the tick of the step in which the job began to wait for it, with its `WAIT <job> FIXTURE` "
                f"event. The timeout of this wait takes its turn in the wakeups step of tick b + {t} (see Ticks). "
                "When its turn comes and the job is still in the wait queue of type k, the job times out: the "
                "simulator writes `TIMEOUT <job> <k>`, and the job leaves the wait queue of type k. "
                f"{after} A job that takes a fixture of type k before the turn of its timeout comes, or that "
                "terminates before, does not time out.")

    def events(self, spec, p):
        events = [Event("TIMEOUT", "job, type", "The wait of the job for a fixture of the type timed out.")]
        if p["mode"] == "SCRAP":
            events.append(Event("SCRAPPED", "job", "The job was scrapped."))
        return events

    def states(self, spec, p):
        return [("SCRAPPED", "it was scrapped")] if p["mode"] == "SCRAP" else []

    def step_notes(self, spec, p):
        head = ("The timeouts of the waits for fixtures that come at tick t (see Fixture timeouts) take their turns "
                "among these waits")
        if p["order"] == "BEGUN":
            note = f"{head}, in the same order: by the order in which the jobs began their waits."
        else:
            when = "first, before" if p["order"] == "FIRST" else "last, after"
            note = (f"{head}, but {when} every other wait, and among themselves in the order in which the jobs began "
                    "their waits.")
        return {"WAKE": [note]}

    def job_fields(self, spec, p):
        return ["timeouts is the number of times the job timed out while it waited for a fixture (see Fixture "
                "timeouts)"]

    def shape_route(self, gen, p, route, focus):
        """In focus, routes take fixtures as in focus of fixtures, so that jobs wait for them long enough to time out,
        and some take a W step, so that timeouts and other waits end at the same ticks. Every route also takes a W
        step as long as the timeout or up to 3 ticks longer, so that a cure that began before a wait for a fixture can
        end in the wakeups step of its timeout, and the orders FIRST and BEGUN differ (the core's cures are at most 5
        ticks long, and the moves at most 2)."""
        if not focus:
            return route
        route = FixturesDef().shape_route(gen, {}, route, True)
        if gen.chance(0.3):
            route = gen.insert(route, gen.rnd.choice(gen.gaps(route)), gen.cure())
        long_cure = f"W{p['timeout'] + gen.rnd.randint(0, 3)}"
        return gen.insert(route, gen.rnd.choice(gen.gaps(route)), long_cure)
