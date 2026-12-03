"""Energy (see engine/features/energy.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange

SCOPES = ("GROUP", "CAR")
HOLDS = ("ALL", "EMPTY")


def whose(p) -> str:
    return "the group" if p["scope"] == "GROUP" else "the car"


class EnergyDef(FeatureDef):
    NAME = "energy"
    TITLE = "Energy"
    ADDED = "The cars now use energy, and an idle car waits instead of departing when too much was used recently"
    CROWDS = True

    def sample_params(self, spec, rnd):
        window = rnd.randint(4, 6)
        return {"start": rnd.choice((2, 3)), "budget": 2 * window - rnd.choice((0, 2)), "window": window,
                "scope": rnd.choice(SCOPES), "hold": rnd.choice(HOLDS)}

    def param_changes(self, spec, p, rnd):
        scope = "CAR" if p["scope"] == "GROUP" else "GROUP"
        hold = "EMPTY" if p["hold"] == "ALL" else "ALL"
        budget = p["budget"] + rnd.choice((-2, 2))
        return [
            ParamChange("scope", scope, "The budget of recent energy now applies to the energy of each car alone"
                        if scope == "CAR" else "The budget of recent energy now applies to the energy of the whole "
                        "group"),
            ParamChange("hold", hold, "A car with riders is now never kept from departing to save energy"
                        if hold == "EMPTY" else "A car with riders can now also be kept from departing to save "
                        "energy"),
            ParamChange("budget", budget, f"The budget of recent energy is now {budget} units instead of "
                                          f"{p['budget']}"),
        ]

    def section(self, spec, p):
        window = p["window"]
        scope = ("the energy that all the cars used" if p["scope"] == "GROUP" else
                 "the energy that the car itself used")
        before = (", so that in the departure step the departures of the cars before it in car order count"
                  if p["scope"] == "GROUP" else "")
        return (f"The cars use energy, counted in units. Each time a car departs, it uses {p['start']} units, at "
                f"the moment of its `DEPART` event. Each time a moving car reaches a floor, it uses 1 unit, at the "
                "moment when it reaches the floor, whether it stops there or not.\n\n"
                f"The recent energy of a car at a moment of tick t is {scope} at ticks t − {window - 1} to t, "
                f"counting at tick t only what was used before that moment{before}. The budget of recent energy is "
                f"{p['budget']} units. An idle car whose recent energy is more than the budget can be kept from "
                "departing (see Ticks).")

    def departure_rules(self, spec, p):
        who = "" if p["hold"] == "ALL" else ", it has no riders"
        text = (f"When the car would depart by the choice below{who} and its recent energy is more than the budget "
                "(see Energy), it does not depart: the simulator writes `ECO <car> <floor>`, with its floor, and "
                "the car does nothing else in this step; it stays `IDLE` and keeps its direction. A car would "
                "depart by the choice below when its direction is not `NONE` and it has work beyond its floor in "
                "its direction, or when none of its calls is of its floor and it has a stop other than its floor.")
        if spec.has("service"):
            text += " A car that goes out of service in this step (see Service) does so whatever its energy."
        return [text]

    def events(self, spec, p):
        return [Event("ECO", "car, floor", "The car did not depart from the floor, as its recent energy was over "
                                           "the budget.")]

    def car_fields(self, spec, p):
        return ["`<energy>` is the number of units of energy that the car used"]

    def report_lines(self, spec, p):
        return ["`ENERGY <units> <eco>`, where units is the number of units of energy that all the cars used, and "
                "eco is the number of `ECO` events."]
