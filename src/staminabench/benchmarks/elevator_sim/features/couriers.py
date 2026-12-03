"""Couriers (see engine/features/couriers.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.service import waiting_again_refs
from staminabench.benchmarks.elevator_sim.texts import and_list, ticks_text

RESUMES = ("NOW", "PAUSE")


def arrived(spec) -> str:
    return "its `ALIGHT` or `ARRIVE` event" if spec.has("stairs") else "its `ALIGHT` event"


class CouriersDef(FeatureDef):
    NAME = "couriers"
    TITLE = "Couriers"
    ADDED = ("Passengers can now travel by a via floor with the new CALL key `via`: they ride to the via floor first "
             "and wait there again for their destination")

    def sample_params(self, spec, rnd):
        return {"resume": rnd.choice(RESUMES), "pause": rnd.randint(2, 4)}

    def param_changes(self, spec, p, rnd):
        if p["resume"] == "NOW":
            changes = [ParamChange("resume", "PAUSE", f"A courier who arrives at its via floor now pauses there for "
                                                      f"{ticks_text(p['pause'])} before it waits again, instead of "
                                                      "waiting again at once")]
        else:
            pause = rnd.choice([v for v in (1, 2, 3, 4, 5) if v != p["pause"]])
            changes = [ParamChange("resume", "NOW", "A courier who arrives at its via floor now begins to wait there "
                                                    "again at once, instead of pausing first"),
                       ParamChange("pause", pause, f"A courier now pauses at its via floor for {ticks_text(pause)} "
                                                   f"instead of {ticks_text(p['pause'])}")]
        return changes

    def section(self, spec, p):
        how = "when it alights there or when its walk ends there (see Stairs)" if spec.has("stairs") else \
            "when it alights there"
        changers = [name for name, on in (("a GOTO command", spec.has("redirect")),
                                          ("a reroute", spec.has("floorclose"))) if on]
        head = (
            "A passenger whose CALL command has the key `via` is a courier: it travels from the floor `from` to the "
            "floor `to` of its command in two legs, by its via floor, the value of the key `via`. The floor `to` is "
            "its final destination. On its first leg, its destination is its via floor"
            + (f", until {' or '.join(changers)} changes it (see below)" if changers else "")
            + "; on its last leg, its destination is its final destination"
            + (f", until {' or '.join(changers)} changes it; a courier stays on its last leg until it arrives at its "
               "destination, whatever that destination is" if changers else "")
            + ". Every rule of the other sections that speaks of the destination "
            "of a passenger, or of its direction or its trip, speaks of the destination of the leg that it is on: so "
            "a courier begins to wait at the floor `from` with the direction toward its via floor. A courier keeps "
            "everything else that its CALL command gave it on both legs.")
        if p["resume"] == "NOW":
            then = (f"Right after {arrived(spec)}, it begins to wait at that floor, as a passenger who has just "
                    "arrived there (see Passengers), with a new waiting number and its `CALL` event.")
            pause = ""
        else:
            stairs = " and after the passengers whose walk ends at that tick (see Stairs)" if spec.has("stairs") else ""
            then = (f"Right after {arrived(spec)}, it enters the state `PAUSED` at that floor.")
            pause = (
                f"A courier who enters the state `PAUSED` at a floor at tick t begins to wait at that floor at tick "
                f"t + {p['pause']}, at the end of the motion step, after the cars{stairs}: it begins to wait there as "
                "a passenger who has just arrived there (see Passengers), with a new waiting number and its `CALL` "
                "event. Couriers who begin to wait at the same tick in this way do so one after another in the order "
                "in which they were created. A `PAUSED` courier neither waits nor rides: its wait time and its ride "
                "time do not grow while it is paused. It has not terminated, so the simulation does not end while it "
                "is paused (see Ticks).")
        first = (f"When a courier on its first leg arrives at its destination, {how}, it finishes its first leg"
                 + (" there. When that floor is not its final destination, it" if changers else " and")
                 + " does not enter the state `DONE`: its final destination becomes its destination, and it is on "
                 f"its last leg. {then}")
        if changers:
            first += (" When that floor is its final destination, its trip ends there: it arrives there as a "
                      "passenger who is not a courier does, and it has no last leg.")
        legs = (first + " When a courier on its last leg arrives at its destination, it finishes its last leg and "
                "arrives there as a passenger who is not a courier does.")
        text = [head, legs] + ([pause] if pause else [])
        meets = []
        if spec.has("redirect"):
            meets.append(
                "A GOTO command for a courier (see Redirect) changes the destination of the leg that it is on. So "
                "the first leg of a courier ends at the destination that it has when it arrives, which can be a "
                "floor other than its via floor, or its final destination. Whether a first leg ends at the final "
                "destination is decided by that destination when the courier arrives, whatever GOTO commands came "
                "before: when a GOTO gives the first leg the final destination and a later GOTO another floor, the "
                "courier finishes its first leg at that other floor and then has a last leg.")
        if spec.has("floorclose"):
            goto = ", as a GOTO command does" if spec.has("redirect") else ""
            meets.append("A reroute (see Closed floors) gives a courier a new destination for the leg that it is "
                         f"on{goto}: so a courier on its first leg whose destination, such as its via floor, is "
                         "closed finishes its first leg at the floor that the reroute gives it, and when that floor is "
                         "its final destination, its trip ends there.")
        stops = [n for n, on in (("CANCEL", spec.has("cancel")), ("GOTO", spec.has("redirect"))) if on]
        if stops and p["resume"] == "PAUSE":
            sections = " and ".join(t for t, on in (("Cancel", spec.has("cancel")), ("Redirect", spec.has("redirect")))
                                    if on)
            meets.append(f"A `PAUSED` courier is in none of the states on which {' and '.join(stops)} commands act, "
                         f"so {'these commands fail' if len(stops) > 1 else 'such a command fails'} for it (see "
                         f"{sections}).")
        if spec.has("cancel") and spec.param("cancel", "riders") == "NEXT":
            meets.append("A courier on its first leg whose cancel is pending (see Cancel) and who alights at its "
                         "destination arrives there as Cancel says for a rider at its destination: its cancel is "
                         "dropped, and it finishes its first leg by the rules above.")
        cars = {"Service": "a car that is going out of service (see Service)",
                "Fire": "a car under recall at the recall floor (see Fire)",
                "Earthquake": "a car that opens during a quake (see Earthquake)"}
        early = [cars[name] for name in waiting_again_refs(spec)]
        if early:
            meets.append(f"A courier who alights before its destination from {and_list(early, 'or')} begins to wait "
                         "there for the destination of the leg that it is on, also when it is on its first leg and "
                         "alights at its final destination.")
        if spec.has("transfers"):
            where = ("the sky lobby, or at the floor that a reroute gave it (see Transfers)," if spec.has("floorclose")
                     else "the sky lobby")
            meets.append("A courier transfers at the sky lobby on either of its legs by the rules of Transfers: a "
                         f"courier who arrives at {where} and transfers there does not finish a leg there, also when "
                         "that floor is its final destination.")
        if spec.has("errands"):
            meets.append("The errand of a courier (see Errands) is for its final destination: a courier who arrives "
                         "at the destination of its first leg never goes on its errand there, unless that destination "
                         "is its final destination and its trip ends there. Its trip back is a trip of one leg, which "
                         "is not counted in `<legs>`: a courier who arrives back from its errand finishes no leg.")
        if meets:
            text.append(" ".join(meets))
        return "\n\n".join(text)

    def call_keys(self, spec, p):
        return [("via=<floor>", "The key `via`, when present, is a floor of the building that differs from `from` "
                                "and `to`, and makes the passenger a courier (see Couriers).")]

    def states(self, spec, p):
        if p["resume"] == "PAUSE":
            return [("PAUSED", "it pauses at the floor where its first leg ended, before its last leg (see "
                               "Couriers)")]
        return []

    def passenger_rules(self, spec, p):
        return ["A courier also begins to wait at the floor where its first leg ends, for its last leg (see "
                "Couriers)."]

    def alight_rules(self, spec, p):
        return ["A courier who alights at the destination of its first leg does not enter the state `DONE` when "
                "that floor is not its final destination (see Couriers)."]

    def step_notes(self, spec, p):
        if p["resume"] == "PAUSE":
            return {"MOTION": ["Then the couriers whose pause ends at tick t begin to wait (see Couriers)."]}
        return {}

    def passenger_fields(self, spec, p):
        return ["`<legs>` is the number of legs that a courier finished, 0, 1 or 2 (see Couriers), and `-` for a "
                "passenger whose CALL command has no key `via`"]

    def call_fields(self, gen, p, name, focus):
        call = next(c for c in gen.calls if c.name == name)
        if gen.chance(0.5 if focus else 0.15):
            return [f"via={gen.rnd.choice([f for f in range(gen.spec.floors) if f not in (call.origin, call.dest)])}"]
        return []
