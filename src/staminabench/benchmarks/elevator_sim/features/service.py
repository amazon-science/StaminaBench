"""Service (see engine/features/service.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import and_list

MODES = ("NOW", "EMPTY")


def arrival_text(spec) -> str:
    """What a rider whose destination is the floor does when a rule makes every rider of its car alight there (Service
    with the mode NOW, Fire with the riders WAIT): it arrives as at any opening of its car at its destination."""
    rules = []
    if spec.has("couriers"):
        rules.append("a courier on its first leg finishes that leg there (see Couriers)")
    if spec.has("transfers"):
        rules.append("a passenger who is going to transfer transfers there (see Transfers)")
    if spec.has("errands"):
        rules.append("a passenger with an errand may go on its errand there (see Errands)")
    if not rules:
        return "enters the state `DONE`"
    return ("arrives there as a rider who alights at its destination when its car opens (see Cars): it enters the "
            "state `DONE`, unless the rules of Cars on such a rider say otherwise: " + and_list(rules))


def passed_floors_text(spec) -> str:
    """The floors at which a moving car that is going out of service (mode NOW) does not stop, as the rules of Cars on
    them win (in the engine, Floorclose.passes and Express.passes come before Service.stop_reason), or ''."""
    rules = [(rule, floors, title) for name, rule, floors, title in (
        ("floorclose", "a moving car never stops at a closed floor", "that is open", "Closed floors"),
        ("express", "the express car never stops at a floor that it does not serve", "that it serves", "Express"))
        if spec.has(name)]
    if not rules:
        return ""
    text = (f" But {' and '.join(r[0] for r in rules)} (see Cars): it stops at the next floor that it reaches "
            f"{' and '.join(r[1] for r in rules)} (see {' and '.join(r[2] for r in rules)}).")
    # A car that halts on its way keeps its forced stop (Service.forced) until it opens its door, by whatever rule:
    # Holddoor's HOLD for an idle car, or the departure rules of Floorclose and Redirect on a rider for its floor (only
    # at a floor that the express car does not serve, as riders bound for a closed floor are rerouted).
    openers = (["a HOLD command for an `IDLE` car (see Holddoor)"] if spec.has("holddoor") else []) + (
        ["the rule of the departure step on an idle car with a rider whose destination is its floor (see Ticks)"]
        if spec.has("express") and (spec.has("floorclose") or spec.has("redirect")) else [])
    if openers:
        text += (" When it halts at such a floor instead (see Cars), it still has that stop to make: when a rule of "
                 f"another section makes it open its door before, such as {and_list(openers, 'or')}, it takes the "
                 "direction `NONE` and all its riders alight, as at that stop.")
    return text


def waiting_again_refs(spec) -> list:
    """The sections by whose rules every rider of a car alights, also before its destination, and begins to wait
    at that floor."""
    refs = []
    if spec.has("service") and spec.param("service", "mode") == "NOW":
        refs.append("Service")
    if spec.has("fire") and spec.param("fire", "riders") == "WAIT":
        refs.append("Fire")
    if spec.has("earthquake") and spec.param("earthquake", "riders") == "WAIT":
        refs.append("Earthquake")
    return refs


class ServiceDef(FeatureDef):
    NAME = "service"
    TITLE = "Service"
    ADDED = "Cars can now be taken out of service for some ticks with the new command SERVICE"
    RESTRICTS_CARS = True
    RESTRICTS_BOARDING = True

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        if p["mode"] == "NOW":
            return [ParamChange("mode", "EMPTY", "A car that a SERVICE command takes out of service now first "
                                                 "delivers its riders, instead of letting them out at once")]
        return [ParamChange("mode", "NOW", "A car that a SERVICE command takes out of service now lets its riders "
                                           "out at once, instead of delivering them first")]

    def section(self, spec, p):
        head = ("A SERVICE command takes a car out of service for a number of ticks. When the elevator group has no "
                "car of that letter, or the car is out of service, or it is going out of service (see below), the "
                "simulator writes `SERVICE_FAILED <car>`, and nothing else happens. Otherwise the simulator writes "
                "`SERVICE <car>`, and each of the calls of the car loses its car. A car that is going out of service "
                "or is out of service cannot take a hall call in the assignment step, and no passenger may board it."
                "\n\n"
                "When the car is `IDLE` and has no riders, it goes out of service at once. Otherwise it is going out "
                "of service from the SERVICE command until it goes out, and "
                + ("what it does depends on its state when the SERVICE command takes effect:" if p["mode"] == "NOW"
                   else "in that time:"))
        if p["mode"] == "NOW":
            cases = [
                "An `IDLE` car opens its door at its floor at once (see Cars), with the direction `NONE`, whatever "
                "the rules of Cars give, so that all its riders alight.",
                "An `OPEN` car lets all its riders alight at once, one by one in boarding order, and then closes its "
                "door at once, with its `CLOSE` event, and goes out of service.",
                "A `MOVING` car stops and opens its door at the next floor it reaches, whatever the rules of Cars "
                "give, with the direction `NONE`, so that all its riders alight." + passed_floors_text(spec),
            ]
            tail = ("When the riders of a car that is going out of service alight in one of these ways, every "
                    "rider alights, not only those whose destination is its floor: the simulator writes `ALIGHT "
                    "<passenger> <car>` for each, in boarding order. A rider whose destination is the floor "
                    f"{arrival_text(spec)}; any other rider begins to wait at that floor, as a passenger who has just arrived there (see Passengers), "
                    "right after its `ALIGHT` event."
                    + (" A rider whose cancel is pending and whose destination is not that floor is cancelled right "
                       "after its `ALIGHT` event instead of waiting (see Cancel)."
                       if spec.has("cancel") and spec.param("cancel", "riders") == "NEXT" else "")
                    + (" This holds also when the car opens its door during a quake (see Earthquake): none of its "
                       "riders leaves the building then."
                       if spec.has("earthquake") and spec.param("earthquake", "riders") == "LEAVE" else "")
                    + " A car that opens in one of these ways gets its open ticks as any "
                    "car that opens, no passenger boards it, and it closes its door when its open ticks run out, by "
                    "the rules of Cars. A car that is going out of service goes out when it closes its door, right "
                    "after its `CLOSE` event. A car that is going out of service and is `IDLE` with no riders in "
                    "the departure step, as when a rule of another section makes it halt instead of opening, goes out "
                    "of service in that step instead of the choice of the step. A car that is going out of service "
                    "and is `IDLE` with riders in the departure step takes the departure step as any car.")
        else:
            cases = [
                "It delivers its riders by the rules of Cars, but it has no calls and stops for no hall call; the "
                "other reasons to stop and the other stops that the rules of Cars and of other sections give it "
                "still apply.",
                "It goes out of service in the departure step, instead of the choice of that step, when it is "
                "`IDLE` and has no riders.",
            ]
            tail = ""
        out = ("When a car goes out of service, the simulator writes `OUT <car> <floor>`, with its floor, the car "
               "enters the state `OUT` and its direction becomes `NONE`. A car that goes out of service at tick t "
               "with a SERVICE command of n ticks comes back at the start of the commands step of tick t + n, "
               "before the commands of that tick: the simulator writes `BACK <car>`, and the car becomes `IDLE` at "
               "its floor, with the direction `NONE`. A car that is out of service stays at its floor and none of the "
               "rules of the Ticks section on cars that are `IDLE`, `MOVING` or `OPEN` applies to it; the rules of "
               "the tally step that other sections give for every car, or for a car in any other state, apply to it "
               "as they say. It is not `IDLE`, so the simulation does not end while a car is out of "
               "service (see Ticks).")
        return head + "\n\n" + "\n".join(f"- {c}" for c in cases) + ("\n\n" + tail if tail else "") + "\n\n" + out

    def commands(self, spec, p):
        return ["`SERVICE at=<tick> car=<car> ticks=<n>` takes a car out of service for n ticks, n ≥ 1 (see "
                "Service)."]

    def workload_notes(self, spec, p):
        return ["The car of a SERVICE command is one of the letters A, B and C, whether the elevator group has that "
                "car or not."]

    def events(self, spec, p):
        return [Event("SERVICE", "car", "A SERVICE command takes the car out of service."),
                Event("SERVICE_FAILED", "car", "A SERVICE command could not take the car out of service."),
                Event("OUT", "car, floor", "The car went out of service at the floor."),
                Event("BACK", "car", "The car came back into service.")]

    def car_states(self, spec, p):
        return [("OUT", "it is out of service, stopped at a floor with its door closed")]

    def alight_rules(self, spec, p):
        if p["mode"] == "NOW":
            return ["When a car that is going out of service opens its door, or is open at its SERVICE command, all "
                    "its riders alight, also those whose destination is another floor (see Service)."]
        return []

    def step_notes(self, spec, p):
        return {"COMMANDS": ["Cars that come back into service at tick t do so first, in car order (see Service)."]}

    def car_fields(self, spec, p):
        return ["`<out>` is the number of ticks at whose tally step the car was in the state `OUT`; a tick in which "
                "the car was only going out of service does not count"]

    def extra_commands(self, gen, p, focus):
        commands = []
        for _ in range(gen.rnd.randint(1, 3) if focus else (1 if gen.chance(0.3) else 0)):
            car = gen.rnd.choice("ABC" if gen.chance(0.1) else gen.spec.car_names())
            tick = gen.rnd.randint(0, 25)
            commands.append((tick, f"SERVICE at={tick} car={car} ticks={gen.rnd.randint(2, 12)}"))
        return commands
