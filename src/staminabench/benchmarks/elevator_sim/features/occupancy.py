"""Occupancy (see engine/features/occupancy.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.groups import counting_titles
from staminabench.benchmarks.elevator_sim.texts import and_list, quoted

STATES = ("ALL", "MOVING")
PEAKS = ("FIRST", "LAST")


def car_state_names(spec):
    """The car states of the spec, those of the features included, in the order of the Cars section."""
    from staminabench.benchmarks.elevator_sim.describe import car_states
    return [s for s, _ in car_states(spec)]


def riders_text(spec) -> str:
    """What the number of riders of a car is, for the rules on occupancy."""
    titles = counting_titles(spec)
    if not titles:
        return "The number of riders of a car is the number of passengers who ride in it."
    sections = and_list([f"the section {t}" for t in titles])
    return ("In this section, the number of riders of a car is its riders count (see Cars): the sum of the numbers "
            f"of riders that its riders count as, by the rules of {sections}, and not the number of passengers who "
            f"ride in it. It is never more than {spec.capacity}.")


def states_summary(states: str) -> str:
    return {"ALL": "every tick, whatever the state of the car",
            "MOVING": "only the ticks at whose tally step the car is `MOVING`"}[states]


class OccupancyDef(FeatureDef):
    NAME = "occupancy"
    TITLE = "Occupancy"
    ADDED = ("The report now counts, for each car, the ticks in which it had each number of riders, and gives the "
             "tick at which the cars had the most riders together")
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"states": rnd.choice(STATES), "peak": rnd.choice(PEAKS)}

    def param_changes(self, spec, p, rnd):
        states = "MOVING" if p["states"] == "ALL" else "ALL"
        peak = "LAST" if p["peak"] == "FIRST" else "FIRST"
        return [
            ParamChange("states", states, f"The `OCCUPANCY` lines now count {states_summary(states)}, instead of "
                                          f"{states_summary(p['states'])}"),
            ParamChange("peak", peak, f"The busiest tick of the `BUSIEST` line is now the {peak.lower()} tally step "
                                      "at which the cars had the most riders together, instead of the "
                                      f"{p['peak'].lower()}"),
        ]

    def section(self, spec, p):
        c = spec.capacity
        if p["states"] == "ALL":
            count = ("each car adds 1 to one of its occupancy counts, whatever its state: a car that has k riders at "
                     "that moment adds 1 to its count for k riders")
        else:
            others = [s for s in car_state_names(spec) if s != "MOVING"]
            count = ("each car that is `MOVING` at that moment adds 1 to one of its occupancy counts: a `MOVING` car "
                     "that has k riders at that moment adds 1 to its count for k riders. A car in any other state, "
                     f"{and_list(quoted(others), 'or')}, adds to none of its counts, even when it has riders")
            if spec.has("breakdowns"):
                count += ", such as a car that broke down between two floors (see Breakdowns)"
        if p["peak"] == "FIRST":
            peak = ("The busiest tick is the tick of the first tally step of the run at which the total riders were the "
                    "most riders: when several tally steps have that number, the earliest of them.")
        else:
            peak = ("The busiest tick is the tick of the last tally step of the run at which the total riders were the "
                    "most riders: when several tally steps have that number, the latest of them.")
        return "\n\n".join([
            "The occupancy counts, for each car, the ticks at whose tally step it had each number of riders, and it "
            f"finds the tick at which the cars had the most riders together. {riders_text(spec)} Each car has "
            f"{c + 1} occupancy counts, one for each number of riders from 0 to {c}, and they are all 0 at tick 0.",
            "In the tally step of each tick, after the rules that the Ticks section gives before this one in that "
            f"step, {count}. The tick at which the simulation ends has no tally step and counts in none of them.",
            "In the same tally step, the total riders are the sum of the numbers of riders of all the cars at that "
            "moment, whatever their states. The most riders are the largest number that the total riders reached at a "
            f"tally step in the run, or 0 when there was no tally step. {peak} When the most riders are 0, there is "
            "no busiest tick.",
        ])

    def step_notes(self, spec, p):
        return {"TALLY": ["Then each car counts its riders, and the total riders are counted (see Occupancy)."]}

    def report_lines(self, spec, p):
        c = spec.capacity
        counts = " ".join(f"<n{k}>" for k in range(c + 1))
        return [f"A line per car, in car order: `OCCUPANCY <car> {counts}`, where n0 to n{c} are the occupancy counts "
                f"of the car for 0 to {c} riders (see Occupancy), one number for each number of riders from 0 up.",
                "`BUSIEST <tick> <riders>`, where tick is the busiest tick, or `-` when there is no busiest tick, and "
                "riders is the most riders (see Occupancy)."]
