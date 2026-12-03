"""Balk (see engine/features/balk.py)."""

from staminabench.benchmarks.elevator_sim.features.base import LEFT_STATE, Event, FeatureDef, ParamChange

COUNTS = ("ALL", "SAME")


def who_text(p) -> str:
    if p["count"] == "ALL":
        return "other passengers already wait at that floor, in either direction"
    return "other passengers already wait at that floor in its direction"


class BalkDef(FeatureDef):
    NAME = "balk"
    TITLE = "Balk"
    ADDED = "A passenger who arrives at a floor where many passengers already wait now leaves at once instead of waiting"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"limit": rnd.randint(2, 4), "count": rnd.choice(COUNTS)}

    def param_changes(self, spec, p, rnd):
        if p["count"] == "ALL":
            count = ParamChange("count", "SAME", "A passenger who begins to wait at a floor now balks by the number of "
                                                 "passengers who wait there in its direction only")
        else:
            count = ParamChange("count", "ALL", "A passenger who begins to wait at a floor now balks by the number of "
                                                "all the passengers who wait there, in either direction")
        limit = rnd.choice([v for v in (2, 3, 4) if v != p["limit"]])
        return [count, ParamChange("limit", limit, f"A passenger now balks when at least {limit} other passengers "
                                                   f"wait at its floor, instead of {p['limit']}")]

    def section(self, spec, p):
        people = ""
        if spec.has("groups"):
            people = (" A group of k (see Groups) counts as k passengers in this number, its companions included, and "
                      "the numbers of riders of Cars play no part in it.")
        elif spec.has("wheelchair"):
            people = " Every passenger counts as 1 in this number, and the numbers of riders of Cars play no part in it."
        return (f"Each time a passenger begins to wait at a floor, whatever the reason, it balks when at least "
                f"{p['limit']} {who_text(p)}. The passengers who already wait there are those in the waiting line of "
                "the floor at that moment, without the passenger itself; they include those whose commands took "
                f"effect earlier in the same commands step.{people}\n\n"
                "A passenger who balks does so right after its `CALL` event: the simulator writes `BALK <passenger> "
                "<floor>`, with the floor, and the passenger terminates in the state `LEFT`. It leaves the waiting "
                "line, so that its hall call goes off when it was the only passenger of the call (see Hall calls)."
                + (" A passenger who balks does not make a `CLOSING` car reopen (see Doortime): it balks before that "
                   "rule looks at it." if spec.has("doortime") and spec.param("doortime", "reopen") == "ON" else ""))

    def events(self, spec, p):
        return [Event("BALK", "passenger, floor", "The passenger left the floor at once, as too many passengers "
                                                  "waited there.")]

    def states(self, spec, p):
        return [LEFT_STATE]

    def passenger_rules(self, spec, p):
        return ["A passenger who begins to wait at a floor where many passengers wait may balk right after its "
                "`CALL` event (see Balk)."]

    def report_lines(self, spec, p):
        return ["`BALKED <n>`, where n is the number of `BALK` events."]

    def shape_calls(self, gen, p, focus):
        """In focus: a crowd at one floor, the lobby half of the time, within a few ticks."""
        if not focus:
            return
        floor = 0 if gen.chance(0.5) else gen.floor()
        start = gen.rnd.randint(0, 12)
        for call in gen.calls:
            if gen.chance(0.6):
                call.origin = floor
                call.dest = gen.other_floor(floor)
                call.tick = start + gen.rnd.randint(0, 3)
