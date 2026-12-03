"""Bypass (see engine/features/bypass.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.groups import EACH_ONCE, counting_titles
from staminabench.benchmarks.elevator_sim.texts import and_list

LOADS = ("FULL", "NEARLY")
CALLS = ("KEEP", "DROP")


def threshold(spec, p) -> int:
    return spec.capacity - (1 if p["load"] == "NEARLY" else 0)


def riders_text(n: int) -> str:
    return "1 rider" if n == 1 else f"{n} riders"


def loaded_text(spec, p) -> str:
    """When a car is loaded. The engine counts the passengers who ride in it, so with Groups or Wheelchair on, the
    text says so: the riders count of the car does not matter."""
    n, c = threshold(spec, p), spec.capacity
    if not counting_titles(spec):
        full = (f"it is full, with {c} riders" if p["load"] == "FULL" else
                f"it has at least {riders_text(n)}, one fewer than the {c} riders that it holds")
        return f"A car is loaded when {full}."
    if p["load"] == "FULL":
        return (f"A car is loaded when {c} passengers ride in it, {EACH_ONCE}. A car in which fewer than {c} "
                "passengers ride is not loaded, whatever its riders count.")
    ride = "1 passenger rides" if n == 1 else f"{n} passengers ride"
    fewer = "no passenger rides" if n == 1 else f"fewer than {n} passengers ride"
    return (f"A car is loaded when at least {ride} in it, one fewer than the {c} riders that a car holds, "
            f"{EACH_ONCE}. A car in which {fewer} is not loaded, whatever its riders count.")


class BypassDef(FeatureDef):
    NAME = "bypass"
    TITLE = "Bypass"
    ADDED = "A loaded car now goes on past the hall calls and takes no new hall call"
    RESTRICTS_CARS = True
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"load": rnd.choice(LOADS), "calls": rnd.choice(CALLS)}

    def param_changes(self, spec, p, rnd):
        load = ("A car is now loaded when it has room for at most one more rider, not only when it is full"
                if p["load"] == "FULL" else "A car is now loaded only when it is full")
        calls = ("A loaded car that bypasses a floor now gives up its calls of that floor" if p["calls"] == "KEEP"
                 else "A loaded car that bypasses a floor now keeps its calls of that floor")
        return [ParamChange("load", "NEARLY" if p["load"] == "FULL" else "FULL", load),
                ParamChange("calls", "DROP" if p["calls"] == "KEEP" else "KEEP", calls)]

    def section(self, spec, p):
        return (f"{loaded_text(spec, p)} A loaded car does not stop for hall calls (see Cars), and it cannot take "
                "a hall call in the assignment step (see Dispatch policy).")

    def order_rules(self, spec, p):
        return ["A loaded car (see Bypass) cannot take a hall call: it is never one of the cars that can take a "
                "call."]

    def stop_rules(self, spec, p):
        reasons = "2, 3 and 4" if spec.stop_any else "2 and 3"
        drop = ("its calls of that floor stay its calls" if p["calls"] == "KEEP" else
                "each of its calls of that floor loses its car at once")
        text = (f"Reasons {reasons} are the reasons that are hall calls. A loaded car (see Bypass) does not stop for "
                "them: when it reaches a floor that is not the destination of any of its riders, no rule of another "
                "section makes it stop there, and one of the reasons that are hall calls holds, the car bypasses the "
                "floor. "
                f"The simulator writes `BYPASS <car> <floor>`, {drop}, and the car does not stop there: it goes on "
                "or halts by the rules below.")
        first = []
        if spec.has("vip") and spec.param("vip", "mode") == "EXPRESS":
            first.append("a car with a VIP rider")
        if spec.has("independent"):
            first.append("an independent car")
        if first:
            text += (f" The rules above by which {and_list(first)} {'does' if len(first) == 1 else 'do'} not stop at "
                     "a floor, whatever the other reasons to stop give, come before this one: such a car does not "
                     "bypass the floor and writes no `BYPASS` event there, and no call loses its car by this rule.")
        return [text]

    def events(self, spec, p):
        return [Event("BYPASS", "car, floor", "The car, which is loaded, went on past a hall call at the floor, or "
                                              "halted there, without opening its door.")]

    def car_fields(self, spec, p):
        return ["`<bypassed>` is the number of `BYPASS` events of the car"]

    def shape_calls(self, gen, p, focus):
        if not focus:
            return
        for call in gen.calls:  # crowds at the lobby fill the cars, which then pass the calls above
            if gen.chance(0.4):
                call.origin, call.dest = 0, gen.rnd.randint(gen.spec.floors // 2, gen.spec.top())
