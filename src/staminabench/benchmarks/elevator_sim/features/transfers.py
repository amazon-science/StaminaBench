"""Transfers (see engine/features/transfers.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange

TRIPS = ("ALL", "UP", "LOBBY")
BOARDS = ("ANY", "OTHER")
TRIPS_SUMMARY = {
    "ALL": "every trip that crosses the sky lobby, up or down, now ends with a transfer there",
    "UP": "only trips up across the sky lobby now transfer there",
    "LOBBY": "only trips from the lobby up across the sky lobby now transfer there",
}


def crossing_text(spec, p) -> str:
    sky = spec.floors // 2
    if p["trips"] == "ALL":
        return (f"when one of f and d is below floor {sky} and the other is above it")
    if p["trips"] == "UP":
        return f"when f is below floor {sky} and d is above it"
    return f"when f is the lobby and d is above floor {sky}"


class TransfersDef(FeatureDef):
    NAME = "transfers"
    TITLE = "Transfers"
    ADDED = "The building now has a sky lobby: passengers whose trip crosses it change cars there"
    RESTRICTS_BOARDING = True

    def sample_params(self, spec, rnd):
        return {"trips": rnd.choice(TRIPS), "board": rnd.choice(BOARDS)}

    def param_changes(self, spec, p, rnd):
        trips = rnd.choice([v for v in TRIPS if v != p["trips"]])
        if p["board"] == "ANY":
            board = ParamChange("board", "OTHER", "A passenger who transfers at the sky lobby now may not board the "
                                                  "car it has just left until that car closes its door")
        else:
            board = ParamChange("board", "ANY", "A passenger who transfers at the sky lobby now may board the car it "
                                                "has just left")
        summary = TRIPS_SUMMARY[trips]
        return [ParamChange("trips", trips, summary[0].upper() + summary[1:]), board]

    def section(self, spec, p):
        sky = spec.floors // 2
        arrives = "when it alights there or when its walk ends there (see Stairs)" if spec.has("stairs") else \
            "when it alights there"
        event = "`ALIGHT` or `ARRIVE`" if spec.has("stairs") else "`ALIGHT`"
        text = [
            f"The sky lobby is floor {sky}, the floor ⌊{spec.floors} / 2⌋ of the building. A trip from a floor f to a "
            f"destination d crosses the sky lobby {crossing_text(spec, p)}. A trip that starts or ends at the sky "
            "lobby does not cross it.",
            "Each time a passenger begins to wait at a floor and is not going to transfer, when its trip from that "
            "floor to its destination crosses the sky lobby, it is going to transfer: right after its `CALL` event, "
            "before any other rule acts on its wait, the sky lobby becomes its destination, and the destination that "
            "it had becomes its onward floor. Its direction does not change. Every rule of the other sections that "
            "speaks of the destination of a passenger, or of its trip, speaks of the sky lobby while the passenger "
            "is going to transfer. A passenger who is going to transfer and begins to wait again at a floor stays "
            "going to transfer, with the same onward floor.",
            f"When a passenger who is going to transfer arrives at the sky lobby, its destination, {arrives}, it "
            f"transfers there and does not enter the state `DONE`. Right after its {event} event, the simulator "
            "writes `TRANSFER <passenger>`, the passenger is no longer going to transfer, its onward floor becomes its "
            "destination, and it begins to wait at the sky lobby, as a passenger who has just arrived there (see "
            "Passengers), with a new waiting number and its `CALL` event.",
        ]
        # The can_board hooks of the other features still act on a passenger who transfers.
        allow = (", as far as the rules of Cars and of the other sections on who may board a car allow, as for any "
                 "waiting passenger" if any(spec.has(n) for n in ("earthquake", "express", "fire", "floorclose",
                                                                   "maintenance", "service", "walkin")) else "")
        if p["board"] == "ANY":
            board = ("A passenger who transfers may board any car at the sky lobby, the car it has just left "
                     f"included{allow}.")
        else:
            reopen = (" A car that reopens (see Doortime) has not closed its door." if spec.has("doortime") else "")
            board = ("A passenger who transfers after it alighted from a car may not board that car until the car "
                     f"closes its door at the sky lobby, with its `CLOSE` event.{reopen} It may board any other car, "
                     f"and that car again once it has closed its door{allow}.")
            if spec.has("stairs"):
                board += f" A passenger who transfers after its walk may board any car{allow}."
            board += (" Only the last transfer of a passenger counts for these rules: when it transfers again before "
                      "the car that it left closes its door, the rule for its new transfer replaces the old one"
                      + (", so that after a transfer after its walk it may board that car too." if spec.has("stairs")
                         else "."))
        meets = [board]
        if spec.has("redirect"):
            meets.append("A GOTO command that gives a passenger who is going to transfer a new destination (see "
                         "Redirect) ends its transfer: the passenger is no longer going to transfer, and the floor `to` "
                         "is its destination. A GOTO command to the sky lobby fails for a passenger who is going to "
                         "transfer, as the sky lobby is its destination. When such a passenger then begins to wait "
                         "again, the rule above applies to its trip from that floor to its new destination.")
        if spec.has("cancel") and spec.param("cancel", "riders") == "NEXT":
            meets.append("A rider who is going to transfer, whose cancel is pending (see Cancel) and who alights at "
                         "the sky lobby arrives there as Cancel says for a rider at its destination: its cancel is "
                         "dropped, and it transfers.")
        if spec.has("floorclose"):
            meets.append("A rider who is going to transfer and whose destination is closed, such as the sky lobby, "
                         "gets a new destination by the rules of Closed floors, and that floor is its destination from "
                         "then on. When the new destination is its onward floor, the rider is no longer going to "
                         "transfer from that moment, and it arrives there as a passenger who is not going to transfer "
                         "does. Otherwise it stays going to transfer, with the same onward floor, and every rule of "
                         "this section that speaks of the sky lobby as its destination, of its arrival and its "
                         "transfer there and of the cars that it may board after the transfer, speaks of its new "
                         "destination instead: when it arrives there, it transfers there and begins to wait there "
                         "for its onward floor.")
        if spec.has("errands"):
            meets.append("A passenger with an errand who transfers at the sky lobby does not go on its errand there "
                         "(see Errands): its errand is for its destination after the transfer. A passenger who comes "
                         "back from its errand begins to wait, so its trip back transfers too when it crosses the sky "
                         "lobby.")
        if spec.has("express"):
            meets.append("So the express car (see Express) takes a passenger who is going to transfer only when it "
                         "serves the sky lobby.")
        text.append(" ".join(meets))
        return "\n\n".join(text)

    def events(self, spec, p):
        return [Event("TRANSFER", "passenger", "The passenger arrived at the sky lobby and changes cars there.")]

    def passenger_rules(self, spec, p):
        return ["A passenger who transfers at the sky lobby begins to wait there again (see Transfers)."]

    def alight_rules(self, spec, p):
        where = ("at its destination, the sky lobby or the floor that a reroute gave it (see Closed floors),"
                 if spec.has("floorclose") else "at the sky lobby")
        return [f"A rider who is going to transfer and alights {where} transfers there instead of entering "
                "the state `DONE` (see Transfers)."]

    def boarding_rules(self, spec, p):
        if p["board"] == "OTHER":
            return ["A passenger who transferred at the sky lobby may not board the car that it left at its last "
                    "transfer until that car closes its door (see Transfers)."]
        return []

    def passenger_fields(self, spec, p):
        return ["`<transfers>` is the number of `TRANSFER` events of the passenger"]

    def shape_calls(self, gen, p, focus):
        if not focus:
            return
        sky = gen.spec.floors // 2
        for call in gen.calls:
            if gen.chance(0.4):
                call.origin = 0 if gen.chance(0.5) else gen.rnd.randrange(0, sky)
                call.dest = gen.rnd.randrange(sky + 1, gen.spec.floors)
                if p["trips"] == "ALL" and gen.chance(0.3):
                    call.origin, call.dest = call.dest, call.origin
