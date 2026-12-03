"""Batching (see engine/features/batching.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.crowding import crowd_calls
from staminabench.benchmarks.elevator_sim.features.floorclose import back_on_text
from staminabench.benchmarks.elevator_sim.texts import and_list

MODES = ("ALL", "NEW")
PERIODS = (2, 3)


def batch_ticks(p) -> str:
    n = p["period"]
    return f"the ticks that are multiples of {n}: ticks 0, {n}, {2 * n}, {3 * n} and so on"


def checks(spec) -> list:
    """The rules that take calls from their cars at the start of the assignment step."""
    return [title for name, title in (("reassign", "Reassign"), ("callage", "Call age")) if spec.has(name)]


class BatchingDef(FeatureDef):
    NAME = "batching"
    TITLE = "Batching"
    ADDED = "Hall calls are now assigned in batches: the calls with no car wait for the next batch tick"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"period": rnd.choice(PERIODS), "mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        if p["mode"] == "ALL":
            mode = ParamChange("mode", "NEW", "Between two batch ticks, the assignment step now assigns the hall "
                                              "calls that lost their car, and only the new calls wait for the next "
                                              "batch tick")
        else:
            mode = ParamChange("mode", "ALL", "Between two batch ticks, the assignment step now assigns no hall "
                                              "call, not even the calls that lost their car")
        period = 5 - p["period"]
        return [mode, ParamChange("period", period, f"The batch ticks are now the multiples of {period} instead of "
                                                    f"the multiples of {p['period']}")]

    def section(self, spec, p):
        head = (f"The batch ticks are {batch_ticks(p)}. At a batch tick, the assignment step assigns the hall calls "
                "that are on and assigned to no car as the Dispatch policy section says. At any other tick, it holds "
                "some of them, or all of them, by the rules of that section: a call that is held is not assigned in "
                "that step and stays assigned to no car.")
        parts = [head]
        if p["mode"] == "NEW":
            parts.append("A hall call goes on when a passenger begins to wait at its floor in its direction while the "
                         "call is off. A call that is on and assigned to no car lost its car when it has been assigned "
                         "to a car at least once since it last went on, whatever made it lose that car. A call that "
                         "goes off and goes on again has not lost its car until it is assigned again, even when that "
                         "happens within one tick."
                         + (" Only a passenger who counts for hall calls (see Hall calls) makes a call go on in this "
                            "way, and a call that comes on again without a `CALL` event, "
                            f"{back_on_text(spec)}, does not go on in this way: when it has been assigned to a car "
                            "since it last went on, it has lost its car."
                            if spec.has("floorclose") else ""))
        meetings = []
        kinds = [k for k, name in (("priority calls", "priority"), ("urgent calls", "callage"),
                                   ("crowded calls", "crowding"),
                                   ("calls in which a VIP passenger waits", "vip")) if spec.has(name)]
        if kinds:
            lost = " that have not lost their car" if p["mode"] == "NEW" else ""
            meetings.append(f"Every kind of call is held in the same way: {and_list(kinds)}{lost} are held like the "
                            "other calls.")
        if spec.has("repress"):
            meetings.append("A pressed call (see Repress) is never held: the assignment step right after the "
                            "`REPRESS` event takes it, batch tick or not.")
        found = checks(spec)
        if found:
            rules = and_list([f"the checks of {t}" for t in found])
            meetings.append(f"Batching changes only which calls with no car the assignment step assigns: {rules}, "
                            "which take calls from their cars and assign them to other cars, happen at every tick, "
                            "batch tick or not.")
        if meetings:
            parts.append(" ".join(meetings))
        return "\n\n".join(parts)

    def order_rules(self, spec, p):
        taken = []
        if p["mode"] == "NEW":
            taken.append("that lost their car (see Batching)")
        if spec.has("repress"):
            taken.append("that are pressed calls")
        if not taken:
            return ["At a tick that is not a batch tick (see Batching), the assignment step holds every call that is "
                    "on and assigned to no car: it assigns none of them, and they stay assigned to no car."]
        return ["At a tick that is not a batch tick (see Batching), the assignment step takes only those of the calls "
                f"that are on and assigned to no car {' or '.join(taken)}, in the order that the rules of this section "
                "give. It holds the others: they stay assigned to no car."]

    def step_notes(self, spec, p):
        return {"ASSIGNMENT": ["At a tick that is not a batch tick, some or all of these calls are held and not "
                               "assigned (see Batching)."]}

    def report_lines(self, spec, p):
        return ["`BATCHING <held>`, where held is the number of times that an assignment step held a hall call (see "
                "Batching): a call that is held in k assignment steps counts k times."]

    def shape_calls(self, gen, p, focus):
        crowd_calls(gen, focus, 3)  # crowds that a car cannot take at once leave calls that lose their car
