"""Call log (see engine/features/callog.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.doortime import crowd_calls
from staminabench.benchmarks.elevator_sim.features.floorclose import back_on_text
from staminabench.benchmarks.elevator_sim.texts import and_list

ATS = ("LAST", "FIRST")


def at_summary(at: str) -> str:
    return {"LAST": "at the `BOARD` event that makes it go off",
            "FIRST": "at the first `BOARD` event of one of its passengers"}[at]


def leaving_cases(spec):
    """The ways, by the features of the spec, in which a waiting passenger leaves the waiting line without boarding."""
    cases = [("patience", "gives up (see Patience)"), ("stairs", "takes the stairs (see Stairs)"),
             ("cancel", "is cancelled (see Cancel)"), ("balk", "balks (see Balk)"),
             ("redirect", "begins to wait again after a GOTO command (see Redirect)"),
             ("floorclose", "is shut out (see Closed floors)"), ("lockout", "is refused (see Lockout)")]
    return [text for name, text in cases if spec.has(name)]


class CallogDef(FeatureDef):
    NAME = "callog"
    TITLE = "Call log"
    ADDED = ("A hall call whose passengers board a car now writes a `SERVED` event, and the report has a call log per "
             "direction")
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"at": rnd.choice(ATS)}

    def param_changes(self, spec, p, rnd):
        at = "FIRST" if p["at"] == "LAST" else "LAST"
        return [ParamChange("at", at, f"A hall call is now served {at_summary(at)}, instead of "
                                      f"{at_summary(p['at'])}")]

    def section(self, spec, p):
        closed = spec.has("floorclose")
        who, other = ("passenger who counts for hall calls (see Hall calls)", "passenger who counts") if closed else \
            ("passenger", "passenger")
        on = (f"A hall call goes on when a {who} begins to wait at its floor in its direction while no other {other} "
              "waits at that floor in that direction: it goes on at the passenger's `CALL` event, and the "
              "tick of that event is the tick at which the call went on. The call is then on until it goes off (see "
              "Hall calls), whatever happens to its first passenger, and it can go on again later. Each time a call "
              "goes on counts once, also when it goes off again in the same step.")
        if closed:
            transfer = (", after the rules of Transfers, so that a passenger who is going to transfer counts by the "
                        "sky lobby as its destination" if spec.has("transfers") else "")
            on += (f" Whether the passenger counts is decided right after its `CALL` event{transfer}: a passenger "
                   "who begins to wait for a closed floor, or at a closed floor, puts no call on.")
        if spec.has("balk"):
            on += (" A passenger who balks (see Balk) puts on its call at its `CALL` event, and the call goes off "
                   "again right after, when no other passenger waits in it.")
        if spec.has("redirect"):
            on += (" A passenger who begins to wait again at its floor after a GOTO command (see Redirect) first "
                   "leaves the waiting line, so that its call goes off when it was its last passenger, and then "
                   "begins to wait as any passenger does: at its new `CALL` event, it puts on the call of its floor "
                   "in its direction when no other passenger waits in that call.")
        if closed:
            on += (f" A call also comes on, by the rules of Hall calls, without a `CALL` event: {back_on_text(spec)}. "
                   "For the call log this is not a going on: on does not count it, and the tick at which the call "
                   "last went on stays the tick of the `CALL` event at which it last went on.")
        counting = " and count for hall calls" if closed else ""
        on += (" The passengers of a call that is on are the passengers who wait at its floor in its direction"
               f"{counting}, and a passenger who boards a car was a passenger of the call of the floor where it "
               "waited, in its direction.")
        c = "the tick at which the call last went on" if closed else "the tick at which the call went on"
        wrong = (" When that passenger boards the wrong way (see Wrong way), the `SERVED` event comes right after its "
                 "`WRONGWAY` event, which comes right after the `BOARD` event." if spec.has("wrongway") else "")
        cases = leaving_cases(spec)
        leaving = (f" A passenger leaves the waiting line without boarding when it {and_list(cases, 'or')}." if cases
                   else "")
        if p["at"] == "LAST":
            served = ("A call is served when it goes off because its last passenger boards a car: right after the "
                      "`BOARD` event of that passenger, the simulator writes `SERVED <floor> <direction> <car> "
                      "<ticks>`, with the floor and the direction of the call, the car that the passenger boarded, "
                      f"and ticks = b − c, where b is the tick of the `BOARD` event and c is {c}.{wrong} A `BOARD` "
                      "event after which other passengers still wait in the call writes no "
                      "`SERVED` event, so that when several passengers of a call board in one doors step, the "
                      "`SERVED` event comes right after the `BOARD` event of the last of them. A call that goes off "
                      f"when its last passenger leaves the waiting line without boarding is not served.{leaving}")
            if closed:
                served += (" A call is served at most once each time it goes on: the `BOARD` event that makes it go "
                           "off serves it only when it has not been served since it last went on, and a call that "
                           "has never gone on is never served. So a call that went off, as its last passenger left "
                           "the waiting line without boarding or as its passengers stopped counting, and came on "
                           "again without a `CALL` event, is served when its last passenger then boards, with c the "
                           "tick at which it last went on; a call that was served and came on again without a `CALL` "
                           "event is not served again until it goes on again.")
        else:
            again = ("is not served then; it can be served when it goes on again, or when it comes on again without a "
                     "`CALL` event (see below)." if closed else
                     "is not served that time it was on; when it goes on again, it can be served again.")
            since = "since the call last went on" if closed else "since the call went on"
            served = ("A call is served at most once each time it is on: at the first `BOARD` event of one of its "
                      f"passengers {since}. Right after that `BOARD` event, whether other passengers still "
                      "wait in the call or not, the simulator writes `SERVED <floor> <direction> <car> <ticks>`, "
                      "with the floor and the direction of the call, the car that the passenger boarded, and ticks = "
                      f"b − c, where b is the tick of the `BOARD` event and c is {c}.{wrong} "
                      "The `BOARD` events of the other passengers of the call, until it goes off, write no "
                      "`SERVED` event, also in the same doors step. A call that goes off before any of its "
                      "passengers boarded since it went on, when its last passenger leaves the waiting line without "
                      f"boarding, {again}{leaving}")
            if closed:
                served += (" A call that goes off and then comes on again without a `CALL` event has not gone on "
                           "again: the first `BOARD` event of one of its passengers since the call last went on "
                           "serves it, with c the tick at which it last went on, whether the call went off and came "
                           "on again in between or not; when one of its passengers boarded since the call last went "
                           "on, no `BOARD` event serves it until the call goes on again. A call that has never gone "
                           "on is never served.")
        totals = ("For each direction, on is the number of times that a hall call in that direction went on, served "
                  "is the number of `SERVED` events in that direction, total is the sum of their ticks, and max is "
                  "the largest of their ticks, or 0 when served is 0.")
        return "\n\n".join([on, served, totals])

    def events(self, spec, p):
        return [Event("SERVED", "floor, direction, car, ticks", "The hall call of the floor in the direction was "
                                                                "served by the car, ticks after it went on (see Call "
                                                                "log).")]

    def report_lines(self, spec, p):
        return ["`CALLOG UP <on> <served> <total> <max>`, with the call log of the hall calls `UP` (see Call log).",
                "`CALLOG DOWN <on> <served> <total> <max>`, with the call log of the hall calls `DOWN` (see Call log)."]

    def shape_calls(self, gen, p, focus):
        crowd_calls(gen, focus and gen.chance(0.5))
