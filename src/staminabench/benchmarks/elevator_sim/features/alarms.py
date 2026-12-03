"""Crowd alarms (see engine/features/alarms.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange

CHECKS = ("COMMANDS", "TALLY")
CLEARS = ("BELOW", "EMPTY")


def check_summary(check: str) -> str:
    return {"COMMANDS": "at the end of the commands step", "TALLY": "in the tally step"}[check]


def clear_summary(clear: str, alarm: int) -> str:
    return {"BELOW": f"at a check at which fewer than {alarm} passengers wait at the floor",
            "EMPTY": "only at a check at which no passenger waits at the floor"}[clear]


class AlarmsDef(FeatureDef):
    NAME = "alarms"
    TITLE = "Crowd alarms"
    ADDED = "Floors now raise a crowd alarm when many passengers wait there, and the report counts the alarms per floor"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"alarm": rnd.randint(2, 4), "check": rnd.choice(CHECKS), "clear": rnd.choice(CLEARS)}

    def param_changes(self, spec, p, rnd):
        check = "TALLY" if p["check"] == "COMMANDS" else "COMMANDS"
        clear = "EMPTY" if p["clear"] == "BELOW" else "BELOW"
        alarm = rnd.choice([v for v in (2, 3, 4) if v != p["alarm"]])
        return [
            ParamChange("check", check, f"The crowd alarms are now checked {check_summary(check)}, instead of "
                                        f"{check_summary(p['check'])}"),
            ParamChange("clear", clear, f"The crowd alarm of a floor now goes off {clear_summary(clear, p['alarm'])}, "
                                        f"instead of {clear_summary(p['clear'], p['alarm'])}"),
            ParamChange("alarm", alarm, f"The threshold of the crowd alarms is now {alarm} waiting passengers instead "
                                        f"of {p['alarm']}"),
        ]

    def section(self, spec, p):
        alarm = p["alarm"]
        if p["check"] == "COMMANDS":
            when = ("at the end of the commands step, after the commands of that tick and after every other rule of "
                    "that step (see Ticks)")
        else:
            when = "in the tally step, right after the rules of that step that the Ticks section gives before this one"
        count = ("For each floor, let n be the number of passengers in its waiting line at that moment, in either "
                 "direction")
        if spec.has("groups"):
            count += ", each passenger counted once, a group too (see Groups)"
        off = f"n is less than {alarm}" if p["clear"] == "BELOW" else "n is 0"
        check = ("Each floor has a crowd alarm, which is on or off; every alarm is off at tick 0. The threshold of the "
                 f"crowd alarms is {alarm} passengers. The alarms are checked once per tick, {when}. At a check, the "
                 f"simulator takes the floors one by one, from floor 0 up. {count}. First, when the alarm of the floor "
                 f"is on and {off}, the alarm goes off, without an event. Then, when the alarm of the floor is off and "
                 f"n is at least the threshold, {alarm}, the alarm goes on: the simulator writes `CROWD <floor> <n>`.")
        if p["clear"] == "BELOW":
            again = (f"So the alarm of a floor is on after a check exactly when at least {alarm} passengers wait "
                     f"there at that check, and a floor writes `CROWD` again only after a check at which fewer than "
                     f"{alarm} passengers waited there.")
        else:
            again = ("So once the alarm of a floor is on, it stays on until a check at which no passenger waits at "
                     "the floor, however many passengers wait there at the checks in between, and the floor writes "
                     "`CROWD` again only after such a check.")
        only = ("Only the waiting lines at the checks count: passengers who begin to wait at a floor and leave its "
                "waiting line between two checks play no part. A passenger counts at a check only while it is in a "
                "waiting line, in the line of the floor where it waits at that moment, and a passenger who begins "
                "to wait more than once counts again each time it waits; a passenger in any other state, such as a "
                "rider or a terminated passenger, does not count. The tick at which the simulation ends has no "
                "check.")
        return "\n\n".join([check, again + " " + only])

    def events(self, spec, p):
        return [Event("CROWD", "floor, n", "The crowd alarm of the floor went on, with n passengers waiting there "
                                           "(see Crowd alarms).")]

    def step_notes(self, spec, p):
        step = "COMMANDS" if p["check"] == "COMMANDS" else "TALLY"
        note = ("Then, at the end of the step, the crowd alarms are checked (see Crowd alarms)."
                if step == "COMMANDS" else "Then the crowd alarms are checked (see Crowd alarms).")
        return {step: [note]}

    def report_lines(self, spec, p):
        return ["A line per floor, from floor 0 up: `ALARMS <floor> <alarms> <on> <most>`, where alarms is the number "
                "of `CROWD` events of the floor, on is the number of checks after which its crowd alarm was on, the "
                "check that turned it on included, and most is the largest n of the floor at a check, 0 when no "
                "passenger waited there at any check (see Crowd alarms)."]

    def shape_calls(self, gen, p, focus):
        """In focus, more trips start at one floor, so that its waiting line grows."""
        if not focus:
            return
        floor = gen.floor()
        for call in gen.calls:
            if gen.chance(0.4) and call.dest != floor:
                call.origin = floor
