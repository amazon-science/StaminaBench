"""Waves (see engine/features/waves.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange

MODES = ("ALL", "SIZE", "PRIORITY")


def release_text(spec, p) -> str:
    also = ["an order whose need is 0"] + (["an order that Credit keeps out (see Credit)"] if credit_waits(spec) else [])
    every = f" Every such order counts, also {' and '.join(also)}."
    if p["mode"] == "ALL":
        return "The wave releases every order in the state `OPEN` that no wave has released yet." + every
    head = (f"The wave releases at most {p['size']} of the orders in the state `OPEN` that no wave has released yet."
            f"{every} When more than {p['size']} such orders wait, it releases ")
    if p["mode"] == "SIZE":
        return head + f"the {p['size']} with the smallest numbers, and the others wait for a later wave."
    return head + (f"the {p['size']} most urgent: the orders are ranked by their priorities at the moment of the "
                   "wave, priority 1 first, and orders of equal priority by their numbers, the smallest first, and "
                   f"the first {p['size']} in this ranking are released. The others wait for a later wave.")


def mode_summary(mode: str, size: int) -> str:
    if mode == "ALL":
        return "A wave now releases every open order that waits for one"
    if mode == "SIZE":
        return f"A wave now releases at most {size} orders, those with the smallest numbers"
    return f"A wave now releases at most {size} orders, the most urgent first"


def credit_waits(spec) -> bool:
    return spec.has("credit") and spec.param("credit", "mode") == "WAIT"


def credit_text(spec) -> str:
    if not credit_waits(spec):
        return ""
    return ("right after the orders that are kept out by the credit of their customers are checked, so that its "
            "`WAVE` event comes after their `CREDIT_OK` events (see Credit), and ")


class WavesDef(FeatureDef):
    NAME = "waves"
    TITLE = "Waves"
    ADDED = "Orders are now released in waves: an order takes part in the allocation step only once a wave released it"
    RESTRICTS_ORDERS = True

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(MODES), "period": rnd.randint(3, 6), "size": rnd.choice((2, 3))}

    def param_changes(self, spec, p, rnd):
        mode = rnd.choice([m for m in MODES if m != p["mode"]])
        period = rnd.choice([v for v in range(3, 7) if v != p["period"]])
        changes = [
            ParamChange("mode", mode, mode_summary(mode, p["size"])),
            ParamChange("period", period, f"Waves now come every {period} ticks instead of every {p['period']}"),
        ]
        if p["mode"] != "ALL":
            size = 5 - p["size"]
            changes.append(ParamChange("size", size, f"The size of a wave is now at most {size} orders instead of "
                                                     f"{p['size']}"))
        return changes

    def section(self, spec, p):
        period = p["period"]
        text = [
            f"Orders are released in waves. The wave ticks are the ticks 0, {period}, {2 * period}, and so on: the "
            f"ticks that are multiples of {period}. An order is not released when it is placed, and it takes no "
            "part in an allocation step until a wave releases it. Once released, it stays released for the rest of "
            "the run.",
            "At every wave tick, a wave happens at the start of the allocation step, " + credit_text(spec)
            + "before the orders that take part are ranked, so that an order placed in the commands step of a wave "
            f"tick can be released at that tick. {release_text(spec, p)} When the wave releases at least one order, the simulator writes `WAVE <n> "
            "<orders>`, where n is the number of the wave and orders lists the names of the orders that it "
            "released, in the order of their numbers, separated by commas without spaces, such as `WAVE 2 "
            "abc,def`. The waves are numbered from 1 in the order of their ticks, and only the waves that release "
            "an order count: a wave that releases no order writes nothing and takes no number.",
            "Waiting for a wave does not change the wait of an order: it grows in every tally step in which the "
            "order is `OPEN` with a need of 1 or more, as for any other order.",
        ]
        if spec.has("cancel"):
            text[-1] += " An order that is cancelled before a wave released it is never released."
        return "\n\n".join(text)

    def events(self, spec, p):
        return [Event("WAVE", "n, orders", "Wave n released the orders, a list of names separated by commas.")]

    def alloc_rules(self, spec, p):
        return ["An order that no wave has released yet does not take part (see Waves)."]

    def step_notes(self, spec, p):
        if credit_waits(spec):
            return {"ALLOCATION": [f"When t is a multiple of {p['period']}, a wave then releases orders, right after "
                                   "that check (see Waves)."]}
        return {"ALLOCATION": [f"When t is a multiple of {p['period']}, a wave first releases orders (see Waves)."]}

    def order_report_fields(self, spec, p):
        return ["`<wave>` is the number of the wave that released the order, or 0 when no wave released it"]
