"""Spec -> the natural-language specification, as an ordered list of sections.

The core sections come first, in a fixed order, then one section per feature in registry order. Features extend the
core sections through the hooks of FeatureDef. A turn message gives the full new text of every section whose text
changed (changes.describe_turn), so every rule lives in exactly one section and no section quotes another.
"""

from typing import List, Tuple

from staminabench.benchmarks.elevator_sim.engine.core_names import FEATURE_TERMINALS
from staminabench.benchmarks.elevator_sim.features import active, policy_owner
from staminabench.benchmarks.elevator_sim.spec import CORE_POLICIES, ElevatorSpec
from staminabench.benchmarks.elevator_sim.texts import and_list, quoted, ticks_text  # noqa: F401

NUMBER_WORDS = {1: "one", 2: "two", 3: "three", 4: "four"}


def intro(spec: ElevatorSpec) -> str:
    return (f"# The elevators of {spec.title}\n\n"
            f"You are building the simulator of the elevator group of {spec.title}. The simulator is a command-line "
            "program. It reads a workload file, simulates the elevators tick by tick, and writes an event log "
            "followed by an end-of-run report to standard output. All times and amounts are integers. Every rule "
            "below is part of the specification and is tested.")


def notes_of(spec: ElevatorSpec, step: str) -> List[str]:
    return [n for d, p in active(spec) for n in d.step_notes(spec, p).get(step, [])]


def joined(text: str, notes: List[str]) -> str:
    return " ".join([text] + notes)


def numbered(items: List[str]) -> str:
    return "\n".join(f"{n}. {item}" for n, item in enumerate(items, 1))


def collect(spec: ElevatorSpec, hook: str) -> List[str]:
    return [s for d, p in active(spec) for s in getattr(d, hook)(spec, p)]


# ----------------------------------------------------------------------
# Core sections
# ----------------------------------------------------------------------

def building(spec: ElevatorSpec) -> str:
    names = list(spec.car_names())
    starts = [f"car {c} at floor {spec.starts[k]}" for k, c in enumerate(names)]
    return (f"The building has {spec.floors} floors, numbered 0 to {spec.top()} from the bottom up. Floor 0 is the "
            f"lobby. The elevator group has {NUMBER_WORDS[len(names)]} cars, {and_list(names)}, and the car order "
            f"is {', '.join(names)}. At tick 0 every car is idle with its door closed and no direction: "
            f"{and_list(starts)}. A car holds at most {spec.capacity} riders, it takes "
            f"{ticks_text(spec.travel)} to travel from one floor to the next, and its door stays open for "
            f"{ticks_text(spec.dwell)} each time it opens (see Cars).\n\n"
            "Time is counted in ticks, numbered from 0. Tick t is the time from t to t+1. A floor is above another "
            "when its number is larger and below it when its number is smaller. There are two directions of "
            "travel: `UP`, toward larger floor numbers, and `DOWN`, toward smaller ones; the opposite of `UP` is "
            "`DOWN` and the opposite of `DOWN` is `UP`. A floor is beyond floor f in the direction `UP` when it is "
            "above f, and in the direction `DOWN` when it is below f. The distance between two floors is the "
            "absolute difference of their numbers.")


def workload(spec: ElevatorSpec) -> str:
    keys = collect(spec, "call_keys")
    call = "`CALL at=<tick> name=<passenger> from=<floor> to=<floor>" + "".join(
        f" [{syntax}]" for syntax, _ in keys) + ("` creates a passenger who arrives at floor `from` and wants to go "
                                                 "to floor `to`.")
    bullets = [call] + collect(spec, "commands")
    key_notes = [sentence for _, sentence in keys]
    notes = collect(spec, "workload_notes")
    return "\n".join([
        "Each line of the workload file is one command, and the file has no blank lines. A line consists of tokens "
        "separated by single spaces. The first token is the command name, and every other token is a `key=value` "
        "pair. The pairs can come in any order. Numeric values are non-negative integers written in decimal, "
        "without leading zeros. Every command has the key `at`, the tick at which it takes effect. The lines are "
        "sorted by `at`, and lines with the same `at` take effect in file order (see Ticks).",
        "",
        *[f"- {b}" for b in bullets],
        "",
        " ".join([
            "Workload files are well formed. Every command has the keys shown without brackets. Passenger names are "
            "words of lowercase letters, and no two CALL commands have the same name. The floors `from` and `to` "
            f"of a CALL command are floors of the building, 0 to {spec.top()}, and they differ."] + key_notes
            + notes),
    ])


def output(spec: ElevatorSpec) -> str:
    rows = [
        ("CALL", "passenger, floor, direction", "The passenger began to wait at the floor, to travel in the "
                                                "direction."),
        ("ASSIGN", "floor, direction, car", "The hall call of the floor in the direction was assigned to the car."),
        ("DEPART", "car, floor, direction", "The car departed from the floor, moving in the direction."),
        ("HALT", "car, floor", "The car, which was moving, stopped at the floor without opening its door."),
        ("OPEN", "car, floor, direction", "The car opened its door at the floor. The direction is the one it took "
                                          "as it opened: `UP`, `DOWN` or `NONE`."),
        ("ALIGHT", "passenger, car", "The passenger got off the car."),
        ("BOARD", "passenger, car", "The passenger got on the car."),
        ("CLOSE", "car, floor", "The car closed its door at the floor."),
    ]
    for e in collect(spec, "events"):
        if all(r[0] != e[0] for r in rows):  # several features can write one event
            rows.append(tuple(e))
    table = "\n".join(f"| `{name}` | {fields} | {meaning} |" for name, fields, meaning in rows)
    return "\n".join([
        "The simulator writes one line per event to standard output, in the order in which the events happen. An "
        "event line starts with the tick at which the event happened, followed by the event name and its fields, "
        "all separated by single spaces. A passenger is written as its name, a car as its letter, a floor as its "
        "number and a direction as `UP`, `DOWN` or `NONE`. After the events, the simulator writes the end-of-run "
        "report (see Report). Nothing else is written.",
        "",
        "| Event | Fields | Meaning |",
        "|---|---|---|",
        table,
        "",
        "For example, `12 BOARD kor B` says that passenger kor got on car B at tick 12.",
    ])


def terminal_states(spec: ElevatorSpec) -> List[str]:
    states = [s for s, _ in collect(spec, "states")]
    return ["`DONE`"] + [f"`{s}`" for s in FEATURE_TERMINALS if s in states]


def passengers(spec: ElevatorSpec) -> str:
    states = [("WAITING", "it waits at a floor for a car"), ("RIDING", "it rides in a car"),
              ("DONE", "it reached its destination")]
    for state in collect(spec, "states"):
        if state not in states:
            states.append(state)
    rules = collect(spec, "passenger_rules")
    cleanups = collect(spec, "termination")
    text = [
        "A passenger has a name and a destination floor, which it gets when its CALL command creates it. At every "
        "moment after it is created, a passenger is in one of these states:",
        "",
        *[f"- `{s}`: {meaning}." for s, meaning in states],
        "",
        f"A passenger terminates when it enters the state {and_list(terminal_states(spec), 'or')}. A terminated "
        "passenger never waits or rides again. The tick of the step in which a passenger terminates is its finish "
        "tick.",
        "",
        " ".join([
            "A passenger begins to wait at a floor when its CALL command creates it, at the floor `from` of the "
            "command. Each floor has a waiting line, which holds the passengers waiting at that floor in waiting "
            "order. Each time a passenger begins to wait at a floor, it gets the next waiting number, 1 for the "
            "first time in the run that a passenger begins to wait, 2 for the next time, and so on; it goes to the "
            "tail of the waiting line of the floor, and the simulator writes `CALL <passenger> <floor> "
            "<direction>`. The direction of a waiting passenger is `UP` when its destination is above the floor "
            "where it waits, and `DOWN` when it is below."] + rules),
    ]
    if cleanups:
        text += ["", "When a passenger terminates in a state other than `DONE`, these things happen after its "
                     "termination event, in this order:", "", numbered(cleanups)]
    return "\n".join(text)


def hall_calls(spec: ElevatorSpec) -> str:
    takes = ", or until a rule of another section takes it from that car" if restricted(spec) or any(
        d.call_rules(spec, p) or d.order_rules(spec, p) for d, p in active(spec)) else ""
    keeps = (f"A call that is on keeps its car until it goes off{takes}." if spec.keep else
             f"A call that is on keeps its car until it goes off{takes}, or until that car closes its door at the "
             "floor of the call while the call is still on (see Cars).")
    return " ".join([
        "Each floor has two hall calls, one for each direction. The hall call of a floor in a direction is on "
        "while at least one passenger waits at that floor in that direction, and off otherwise: a call goes off "
        "when its last waiting passenger leaves the waiting line, whatever the reason and whatever car that "
        "passenger boards. The first passenger of a call that is on is the first passenger of the waiting line of "
        "its floor who waits in its direction. A call that is on is assigned to one car or to no car. A call is "
        "assigned in the assignment step (see Dispatch policy).", keeps,
        "A call that goes off or loses its car is assigned to no car, and a call that is on and assigned to no car "
        "stays so until an assignment step assigns it. The hall calls assigned to a car are its calls."]
        + collect(spec, "call_rules"))


def ties_text(spec: ElevatorSpec) -> str:
    if spec.ties == "ORDER":
        return "Cars that the policy ranks equal go in car order."
    return ("Among cars that the policy ranks equal, a car in the state `IDLE` comes before a car in any other state, "
            "whatever its direction and riders, and cars that are both `IDLE` or both in other states go in car order.")


def floor_of_car() -> str:
    return ("The floor of a car is the floor where it is, or, while it moves, the floor that it last reached or "
            "departed from.")


def core_policy_text(spec: ElevatorSpec) -> str:
    if spec.policy == "NEAREST":
        return ("The dispatch policy is `NEAREST`: the call goes to the car whose floor is nearest to the floor of "
                f"the call. {floor_of_car()} {ties_text(spec)}")
    if spec.policy == "LEAST":
        return ("The dispatch policy is `LEAST`: the call goes to the car with the fewest calls, counting the calls "
                "assigned earlier in the same step, and among cars with equally few calls, to the one whose floor "
                f"is nearest to the floor of the call. {floor_of_car()} {ties_text(spec)}")
    return ("The dispatch policy is `ROUND`: the cars take the calls in turn. The call goes to the first car that "
            "can take it after the car that got the previous call assigned by this policy, in car order, going from "
            "the last car back to car A and ending with the car that got the previous call itself, so that this car "
            "gets the call when no other car can take it; the first call that the policy assigns in the run goes to "
            "the first car that can take it, starting with car A.")


def restricted(spec: ElevatorSpec) -> bool:
    return any(d.RESTRICTS_CARS for d, _ in active(spec))


def dispatch(spec: ElevatorSpec) -> str:
    if spec.policy in CORE_POLICIES:
        text = core_policy_text(spec)
    else:
        d = policy_owner(spec)
        text = d.policy_text(spec, spec.params(d.NAME))
    can = "the cars that can take it by the rules of the other sections" if restricted(spec) else "all the cars"
    head = ("In the assignment step, the simulator takes the hall calls that are on and assigned to no car, in the "
            "order of the waiting numbers of their first passengers, the smallest first. For each of them, it picks "
            f"a car by the dispatch policy among {can}, assigns the call to that car and writes `ASSIGN <floor> "
            "<direction> <car>`." + (" When no car can take a call, the call stays assigned to no car."
                                     if restricted(spec) else "")
            + " A call assigned earlier in the step counts for the calls after it.")
    return "\n\n".join([head, text] + collect(spec, "order_rules"))


def boarding_restricted(spec: ElevatorSpec) -> bool:
    return any(d.RESTRICTS_BOARDING for d, _ in active(spec))


def car_states(spec: ElevatorSpec) -> List[Tuple[str, str]]:
    states = [("IDLE", "it is stopped at a floor with its door closed"),
              ("MOVING", "it travels from a floor to the next one"),
              ("OPEN", "it is stopped at a floor with its door open")]
    for state in collect(spec, "car_states"):
        if state not in states:
            states.append(state)
    return states


def reasons_to_stop(spec: ElevatorSpec) -> List[str]:
    reasons = ["a rider of the car has that floor as its destination;",
               "one of its calls is the hall call of that floor in its direction;"]
    if spec.stop_any:
        may = (", at least one passenger of that call may board the car (see below)" if boarding_restricted(spec)
               else "")
        reasons.append("the hall call of that floor in its direction is on, whether it is assigned to the car, to another car or "
                       "to no car, the car "
                       f"has fewer than {spec.capacity} riders{may}, and it has work beyond that floor in its "
                       "direction;")
    reasons.append("one of its calls is the hall call of that floor in the opposite direction, and it has no work "
                   "beyond that floor in its direction.")
    return reasons


def cars(spec: ElevatorSpec) -> str:
    states = car_states(spec)
    extra_stops = collect(spec, "stops_text")
    stops = and_list(["the destinations of its riders", "the floors of its calls"] + extra_stops)
    travel = " ".join([f"A car takes {ticks_text(spec.travel)} to travel to the next floor."]
                      + collect(spec, "travel_rules"))
    door = " ".join([f"When a car opens, it gets {spec.dwell} open {'tick' if spec.dwell == 1 else 'ticks'}. In each doors step in which it is open, "
                     "after the boarding, its open ticks go down by 1, and when they reach 0, it closes its door "
                     "(see Ticks)."] + collect(spec, "door_rules"))
    reach = ("When a moving car reaches a floor, that floor becomes its floor, and it stops there and opens its door "
             "when one of these holds:\n\n" + numbered(reasons_to_stop(spec)))
    stop_rules = collect(spec, "stop_rules")
    if stop_rules:
        reach += "\n\n" + " ".join(stop_rules)
    reach += ("\n\nOtherwise, when it has work beyond the floor in its direction, it goes on toward the next floor in "
              "its direction. Otherwise it halts: the simulator writes `HALT <car> <floor>`, and the car becomes "
              "`IDLE` at that floor and keeps its direction.")
    directions = [
        "its direction, when that is not `NONE` and the car has work beyond the floor in it;",
        "otherwise, the direction of its call of the floor, when one of its calls is of that floor; when both calls "
        "of the floor are its calls, its direction, or `UP` when it has none;",
        "otherwise, the opposite of its direction, when its direction is not `NONE` and the car has work beyond the "
        "floor in the opposite direction;",
        "otherwise `NONE`.",
    ]
    opening = ("A car that opens its door at its floor first takes a direction:\n\n" + numbered(directions) + "\n\n"
               + " ".join(["Then the simulator writes `OPEN <car> <floor> <direction>`, the car becomes `OPEN`, and "
                           "its riders whose destination is the floor alight, one by one in boarding order: for each, "
                           "the simulator writes `ALIGHT <passenger> <car>`, and the passenger leaves the car and "
                           "enters the state `DONE`."] + collect(spec, "alight_rules") + collect(spec, "open_rules")))
    boarding = " ".join([
        "In each doors step in which a car is open, passengers board it before its open ticks go down. First, when "
        "the direction of the car is `NONE` and passengers wait at its floor, the car takes the direction of the "
        "first passenger of the waiting line"
        + (" who may board it" if boarding_restricted(spec) else "") + ". Then the passengers who wait at its floor "
        "in its direction" + (" and who may board it" if boarding_restricted(spec) else "") + " try to board it one "
        "by one, in waiting order. Each of "
        f"them boards when the car has fewer than {spec.capacity} riders: the simulator writes `BOARD <passenger> "
        "<car>`, the passenger leaves the waiting line and becomes a rider of the car, in the state `RIDING`, and "
        "when it was the last passenger of its hall call, the call goes off. A passenger who does not board stays "
        "in the waiting line."]
        + (["A waiting passenger may board a car unless a rule of another section says that it may not. Whether "
            "the passenger has room in the car, by its number of riders or by any other rule on room, does not "
            "change whether it may board the car: a passenger who may board a car does not board it when it has no "
            "room."] if boarding_restricted(spec) else [])
        + collect(spec, "boarding_rules"))
    closing = ("When a car closes its door, the simulator writes `CLOSE <car> <floor>`, and the car becomes `IDLE` "
               "and keeps its direction. " + ("Its calls of that floor that are still on stay its calls." if spec.keep
                                              else "Each of its calls of that floor that is still on loses its car."))
    departing = ("When a car departs from its floor in a direction, the simulator writes `DEPART <car> <floor> "
                 "<direction>`, and the car takes that direction and becomes `MOVING`. " + travel + " A car that "
                 "departs at tick t and takes k ticks to travel reaches the next floor in the motion step of tick "
                 "t + k; when it goes on past a floor that it reaches at tick t, it reaches the floor after it in the "
                 "motion step of tick t + k in the same way.")
    return "\n".join([
        "At every moment, a car is in one of these states:",
        "",
        *[f"- `{s}`: {meaning}." for s, meaning in states],
        "",
        "A car is idle when it is in the state `IDLE`, whatever its direction, riders and calls; wherever a rule "
        "speaks of an idle car, it means this. A car also has a direction, `UP`, `DOWN` or `NONE`. The riders of a "
        "car are the passengers who ride in it, "
        f"in boarding order. The stops of a car are {stops}. A car has work beyond floor f in a direction when one "
        "of its stops is beyond f in that direction.",
        "",
        departing,
        "",
        reach,
        "",
        opening,
        "",
        door,
        "",
        boarding,
        "",
        closing,
    ])


def departure_text(spec: ElevatorSpec) -> str:
    rules = collect(spec, "departure_rules")
    core = [
        "when its direction is not `NONE` and it has work beyond its floor in its direction, it departs in its "
        "direction;",
        "otherwise, when one of its calls is of its floor, it opens its door at its floor (see Cars);",
        "otherwise, when its direction is not `NONE` and it has work beyond its floor in the opposite direction, it "
        "departs in the opposite direction;",
        "otherwise, when its direction is `NONE` and it has a stop other than its floor, it departs toward its "
        "nearest such stop: `UP` when that stop is above its floor and `DOWN` when it is below, and `UP` when the "
        "nearest stops above and below are equally near;",
        "otherwise, its direction becomes `NONE`, and it stays idle.",
    ]
    head = "Departure. For each car in car order that is `IDLE`:"
    if len(rules) > 1:
        head = ("Departure. For each car in car order that is `IDLE`, the rules below are taken in this order, and "
                "each of them applies only to a car to which none of the rules before it applies:")
    if rules:
        head += " " + " ".join(rules) + " Otherwise:"
    return head + "\n" + "\n".join(f"   - {c}" for c in core)


def ticks(spec: ElevatorSpec) -> str:
    end = joined(
        "End check. The simulation ends at tick t when every command of the workload file has taken effect, every "
        "passenger that has been created has terminated and every car is `IDLE`. It also ends at this point at tick "
        f"{spec.horizon}, whatever is left. The simulator then writes the report (see Report), and the steps below "
        "do not happen.", notes_of(spec, "END"))
    motion = joined(
        "Motion. For each car in car order that is `MOVING`, when this is the tick at which it reaches the next "
        "floor in its direction, it reaches that floor (see Cars).", notes_of(spec, "MOTION"))
    commands = joined(
        "Commands. The commands with `at=t` take effect, in file order. A CALL command creates its passenger, who "
        "begins to wait at its floor (see Passengers).", notes_of(spec, "COMMANDS"))
    assignment = joined("Assignment. The hall calls that are on and assigned to no car are assigned (see Dispatch "
                        "policy).", notes_of(spec, "ASSIGNMENT"))
    doors = joined(
        "Doors. For each car in car order that is `OPEN`, passengers board it, then its open ticks go down by 1, "
        "and when they reach 0, it closes its door (see Cars).", notes_of(spec, "DOORS"))
    departure = departure_text(spec)
    dep_notes = notes_of(spec, "DEPARTURE")
    if dep_notes:
        departure += "\n\n   " + " ".join(dep_notes)
    tally = joined("Tally. The wait time of every waiting passenger grows by 1, and the ride time of every rider "
                   "grows by 1.", notes_of(spec, "TALLY"))
    middle = [assignment, doors] if spec.assign_first else [doors, assignment]
    steps = [end, motion, commands] + middle + [departure, tally]
    start = notes_of(spec, "START")
    head = ("The simulation runs tick by tick, from tick 0. At the start of tick t, the simulator takes these steps "
            "in order. Every event of a step is written with tick t.")
    if start:
        head += " " + " ".join(start)
    if len(start) > 1:
        head += (" When several of the things that these sentences describe happen at tick t, they happen one after "
                 "another, in the order of the sentences.")
    return "\n".join([head, ""] + [f"{n}. {s}" for n, s in enumerate(steps, 1)])


def report(spec: ElevatorSpec) -> str:
    pfields = collect(spec, "passenger_fields")
    cfields = collect(spec, "car_fields")
    pnames = "".join(f" <{f.split(' ', 1)[0].strip('`<>')}>" for f in pfields)
    cnames = "".join(f" <{f.split(' ', 1)[0].strip('`<>')}>" for f in cfields)
    ptext = (" " + " ".join(f"The field {f}." for f in pfields)) if pfields else ""
    ctext = (" " + " ".join(f"The field {f}." for f in cfields)) if cfields else ""
    lines = [
        "`END <t>`, where t is the tick at which the simulation ended.",
        f"A line per passenger, in the order in which the passengers were created: `PASSENGER <name> <state> "
        f"<finish> <wait> <ride>{pnames}`. The state is the state of the passenger at the end. The finish is its "
        "finish tick, or `-` when it has not terminated. The wait is its wait time, the number of ticks in which it "
        f"waited at floors, and the ride is its ride time, the number of ticks in which it rode in cars.{ptext}",
        f"A line per car, in car order: `CAR <car> <floor> <floors> <opens>{cnames}`, where floor is its floor at "
        "the end, floors is the number of floors it reached while moving, and opens is the number of its `OPEN` "
        f"events.{ctext}",
    ] + collect(spec, "report_lines")
    return "\n".join(["After the last event, the simulator writes the report, with these lines in this order:", ""]
                     + [f"{n}. {line}" for n, line in enumerate(lines, 1)])


CORE_SECTIONS = (
    ("Building", building),
    ("Workload file", workload),
    ("Output", output),
    ("Passengers", passengers),
    ("Hall calls", hall_calls),
    ("Dispatch policy", dispatch),
    ("Cars", cars),
    ("Ticks", ticks),
    ("Report", report),
)


def spec_sections(spec: ElevatorSpec) -> List[Tuple[str, str]]:
    """(title, body) of every section, in order."""
    sections = [(title, fn(spec)) for title, fn in CORE_SECTIONS]
    sections += [(d.TITLE, d.section(spec, p)) for d, p in active(spec)]
    return sections


def render_section(title: str, body: str) -> str:
    return f"## {title}\n\n{body}"


def describe_spec(spec: ElevatorSpec) -> str:
    return "\n\n".join([intro(spec)] + [render_section(t, b) for t, b in spec_sections(spec)]) + "\n"
