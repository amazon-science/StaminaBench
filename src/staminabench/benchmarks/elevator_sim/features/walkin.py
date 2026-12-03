"""Walkin (see engine/features/walkin.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange

MODES = ("OPENED", "FIRST")
PRESSES = ("ON", "OFF")


class WalkinDef(FeatureDef):
    NAME = "walkin"
    TITLE = "Walk-in"
    ADDED = "A passenger who has just begun to wait can now miss a car whose door is open at its floor"
    RESTRICTS_BOARDING = True

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(MODES), "press": rnd.choice(PRESSES)}

    def param_changes(self, spec, p, rnd):
        if p["mode"] == "OPENED":
            mode = ParamChange("mode", "FIRST", "A passenger who has just begun to wait now may not board any car in "
                                                "that tick, instead of only the cars open since an earlier tick")
        else:
            mode = ParamChange("mode", "OPENED", "A passenger who has just begun to wait now may not board only the "
                                                 "cars open since an earlier tick in that tick, instead of any car")
        if p["press"] == "ON":
            press = ParamChange("press", "OFF", "A passenger who misses an open car no longer presses its door button")
        else:
            press = ParamChange("press", "ON", "A passenger who misses an open car now presses its door button, which "
                                               "keeps the door open 1 tick longer")
        return [mode, press]

    def section(self, spec, p):
        if p["mode"] == "OPENED":
            closing = " or `CLOSING`" if spec.has("doortime") else ""
            cars = (f"a car that is `OPEN`{closing} and whose last `OPEN` event was written at a tick before t. A car "
                    "whose `OPEN` event is written at tick t, before or after the passenger begins to wait, is not "
                    "such a car, and this rule does not keep the passenger from boarding it in the doors step of tick "
                    "t")
        else:
            cars = "any car"
        text = [
            "A passenger who has just begun to wait may miss a car. At tick t, a passenger who began to wait at tick "
            f"t, at any point of that tick and for any reason, may not board {cars}. From tick t + 1 on, this rule no "
            "longer acts on it, until it begins to wait again. This holds for every rule of the other sections that "
            "speaks of a passenger who may board a car. So such a passenger does not board such a car in the doors "
            "step of tick t: it stays in the waiting line, and the door of the car may close in front of it."]
        if spec.has("doortime") and spec.param("doortime", "reopen") == "ON":
            which = ("a `CLOSING` car whose last `OPEN` event was before tick t" if p["mode"] == "OPENED"
                     else "any `CLOSING` car")
            text[0] += f" Nor does it make {which} reopen at tick t (see Doortime)."
        if p["press"] == "ON":
            balk = (" A passenger who balks (see Balk) presses no button." if spec.has("balk") else "")
            later = [k for k, name in (("is shut out (see Closed floors)", "floorclose"),
                                       ("is refused (see Lockout)", "lockout")) if spec.has(name)]
            events = [e for e, name in (("`SHUT_OUT`", "floorclose"), ("`DENIED`", "lockout")) if spec.has(name)]
            if later:
                balk += (f" A passenger who {' or '.join(later)} right after its `CALL` event presses the button "
                         f"first: its `WALKIN` events come before its {' or '.join(events)} event.")
            press = (
                "A passenger who misses an open car presses its door button. When a passenger begins to wait at a "
                "floor, right after its `CALL` event, for each car in car order that is `OPEN` at that floor, whose "
                "direction is the direction of the passenger or `NONE`, and that the passenger may not board by the "
                "rule above, whatever the rules of the other sections say on who may board it, the simulator writes "
                "`WALKIN <passenger> <car>`, and the open ticks of the car grow by 1 at once."
                + (" The section Reopen says which of these ticks count in the open ticks that a car got at its "
                   "`OPEN` event." if spec.has("reopen") else "")
                + balk)
            text.append(press)
        return "\n\n".join(text)

    def events(self, spec, p):
        if p["press"] == "ON":
            return [Event("WALKIN", "passenger, car", "The passenger, who just began to wait, pressed the door button "
                                                      "of the open car, which it missed.")]
        return []

    def boarding_rules(self, spec, p):
        return ["A passenger who began to wait in the current tick may not board some cars (see Walk-in)."]

    def door_rules(self, spec, p):
        if p["press"] == "ON":
            return ["A passenger who misses a car can make its open ticks grow by 1 (see Walk-in)."]
        return []

    def car_fields(self, spec, p):
        if p["press"] == "ON":
            return ["`<walkins>` is the number of `WALKIN` events of the car"]
        return []

    def shape_calls(self, gen, p, focus):
        if not focus:
            return
        for call in list(gen.calls):
            if gen.chance(0.4) and len(gen.calls) < 15:
                gen.calls.append(type(call)(call.tick + gen.rnd.randint(1, 3), gen.new_name(), call.origin,
                                            gen.other_floor(call.origin)))
        gen.calls.sort(key=lambda c: c.tick)
