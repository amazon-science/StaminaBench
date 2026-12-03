"""Starvation (see engine/features/starvation.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.hotlots import held_out
from staminabench.benchmarks.factory_sim.texts import and_list, ticks_text

LIMITS = tuple(range(6, 13))
ORDERS = ("LONGEST", "RULE")  # starving jobs in the order of their queue stays, or in their rule order


class StarvationDef(FeatureDef):
    NAME = "starvation"
    TITLE = "Starvation"
    ADDED = "A job that stays long in a queue now starves, and starving jobs come first in the rule order"
    CROWDS = True  # jobs starve in long queues

    def sample_params(self, spec, rnd):
        return {"limit": rnd.choice(LIMITS), "order": rnd.choice(ORDERS)}

    def param_changes(self, spec, p, rnd):
        new = rnd.choice([v for v in LIMITS if v != p["limit"]])
        if p["order"] == "LONGEST":
            order = ParamChange("order", "RULE", "Starving jobs now keep their order by the rules before among "
                                                 "themselves, instead of coming in the order of their queue stays")
        else:
            order = ParamChange("order", "LONGEST", "Starving jobs now come in the order of their queue stays, the "
                                                    "longest first, instead of in their order by the rules before")
        return [ParamChange("limit", new, f"A queued job now starves after {ticks_text(new)} in its queue instead of "
                                          f"{ticks_text(p['limit'])}"),
                order]

    def section(self, spec, p):
        n = p["limit"]
        text = ("The queue stay of a queued job at tick t is t − e, where e is the tick of its last `QUEUE` event. A "
                f"queued job starves when its queue stay is {n} or more: a job that enters a queue at tick e and stays "
                f"in it starves from tick e + {n} on, in every step of that tick and of the later ticks, until it "
                "leaves the queue. A job that leaves its queue and enters a queue again, for any reason, has a new "
                "last `QUEUE` event, so that its queue stay starts again from 0.")
        heads = [phrase for phrase, on in (
            ("an expedited job (see Expedite)", spec.has("expedite") and spec.param("expedite", "head")),
            ("an overdue job (see Queue time)", spec.has("qtime") and spec.param("qtime", "mode") == "EXPEDITE")) if on]
        if heads:
            text += (f" A job that moves to the head of its queue without leaving it, such as {and_list(heads, 'or')}, "
                     "has no new `QUEUE` event and keeps its queue stay.")
        if spec.has("hold") and spec.param("hold", "queued") == "STAY":
            text += (" A held job that stays in its queue (see Hold) keeps its last `QUEUE` event, so that its queue "
                     "stay grows while it is held, and it can starve then.")
        return (text + "\n\nStarving changes only the rule order of the queues (see Dispatching rule). It does not "
                "change the priority or the effective priority of a job.")

    def order_rules(self, spec, p):
        if p["order"] == "LONGEST":
            among = ("The starving jobs come in the order of their queue stays, the longest first, and starving jobs "
                     "with equal queue stays keep that order among themselves.")
        else:
            among = "The starving jobs keep that order among themselves."
        text = ("Starvation changes the rule order (see Starvation): from the order that the paragraphs above give, "
                "the starving jobs of the queue come first, and then the other jobs, in that order among themselves. "
                f"{among} The rule order at tick t uses the queue stays at tick t.")
        if spec.has("hotlots"):
            text += " So a starving job comes before every hot job that does not starve."
        return [text + held_out(spec, "starving or not")]
