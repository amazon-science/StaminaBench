"""Redirect (see engine/features/redirect.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange

SAMES = ("KEEP", "AGAIN")


class RedirectDef(FeatureDef):
    NAME = "redirect"
    TITLE = "Redirect"
    ADDED = "Passengers can now get a new destination with the new command GOTO"

    def sample_params(self, spec, rnd):
        return {"same": rnd.choice(SAMES)}

    def param_changes(self, spec, p, rnd):
        if p["same"] == "KEEP":
            return [ParamChange("same", "AGAIN", "A waiting passenger whose GOTO command keeps its direction now "
                                                 "begins to wait again, instead of keeping its place")]
        return [ParamChange("same", "KEEP", "A waiting passenger whose GOTO command keeps its direction now keeps its "
                                            "place in the waiting line, instead of beginning to wait again")]

    def section(self, spec, p):
        fails = ["no passenger with that name has been created", "the passenger has terminated",
                 "`to` is the destination of the passenger",
                 "the passenger is `WAITING` and `to` is the floor where it waits"]
        states = ["`WAITING`", "`RIDING`"]
        if spec.has("cancel") and spec.param("cancel", "riders") == "NEXT":
            fails.append("the passenger is a rider whose cancel is pending (see Cancel)")
        if spec.has("errands"):
            fails.append("the passenger is `AWAY` and `to` is the floor of its errand (see Errands)")
            states.append("`AWAY`")
        fails.append(f"the passenger is in a state other than {', '.join(states[:-1])} and {states[-1]}")
        head = ("A GOTO command takes effect at its point of the commands step and gives the passenger with that "
                "name the floor `to` as its new destination. The command fails in each of these cases:\n\n"
                + "\n".join(f"- {f};" for f in fails[:-1]) + f"\n- {fails[-1]}.\n\n"
                "When it fails, the simulator writes `GOTO_FAILED <name>`, with the name of the command, and nothing "
                "else happens. Otherwise the simulator writes `GOTO <passenger> <floor>`, with the floor `to`, the "
                "destination of the passenger becomes `to`, and then:")
        leaves = ("the passenger leaves the waiting line, so that the hall call of its old direction goes off, and "
                  "loses its car, when it was the last passenger of that call (see Hall calls); then it begins to wait "
                  "again at the same floor (see Passengers): it gets a new waiting number, goes to the tail of the "
                  "waiting line, and the simulator writes `CALL <passenger> <floor> <direction>`, with its new "
                  "direction.")
        if p["same"] == "KEEP":
            closed = (", unless the new destination is a closed floor and the call goes off as the passenger no "
                      "longer counts (see Closed floors)" if spec.has("floorclose") else "")
            waiting = (f"A `WAITING` passenger: when its direction changes with the new destination, {leaves} When its "
                       "direction does not change, it keeps its place in the waiting line and its waiting number, and "
                       f"its hall call keeps its car{closed}.")
        else:
            closed = (" When the new destination is a closed floor, the passenger does not count for hall calls (see "
                      "Closed floors), so that the call does not come on again for it." if spec.has("floorclose")
                      else "")
            waiting = ("A `WAITING` passenger: whether its direction changes with the new destination or not, "
                       f"{leaves} So a passenger whose direction does not change and who was the only passenger of "
                       "its hall call makes the call go off, lose its car and come on again, assigned to no "
                       f"car.{closed}")
        counts = []
        if spec.has("patience"):
            counts.append("its patience count (see Patience)")
        if spec.has("stairs"):
            counts.append("its wait at its floor (see Stairs)")
        if counts:
            what = " and ".join(counts)
            if p["same"] == "KEEP":
                waiting += (f" A passenger who keeps its place keeps {what}; one who begins to wait again starts "
                            "them again from 0.")
            else:
                waiting += f" A passenger who begins to wait again starts {what} again from 0."
        riding = ("A `RIDING` passenger stays a rider, and the stops of its car change at once: a moving car stops, "
                  "goes on or halts at the next floor that it reaches by its new stops (see Cars). When its car is "
                  "`OPEN` at the floor `to`, the passenger alights at once: the simulator writes `ALIGHT <passenger> "
                  "<car>`, and it arrives at its destination as a rider who alights there when the car opens. A car "
                  "that is `IDLE` at the floor `to` opens its door there in the departure step (see Ticks).")
        cases = [waiting, riding]
        if spec.has("errands"):
            cases.append("A passenger who is `AWAY` on its errand (see Errands) stays away; the new destination is "
                         "the floor that it travels to when it comes back.")
        return head + "\n\n" + "\n".join(f"- {c}" for c in cases)

    def commands(self, spec, p):
        return ["`GOTO at=<tick> name=<passenger> to=<floor>` gives a passenger a new destination (see Redirect)."]

    def workload_notes(self, spec, p):
        return ["The name of a GOTO command is a word of lowercase letters: it may be the name of no passenger, or "
                "the name of a passenger whose CALL command comes later in the file. Its floor `to` is a floor of "
                f"the building, 0 to {spec.top()}."]

    def events(self, spec, p):
        return [Event("GOTO", "passenger, floor", "The passenger got the floor as its new destination."),
                Event("GOTO_FAILED", "name", "A GOTO command for the name failed.")]

    def departure_rules(self, spec, p):
        return ["When one of its riders has its floor as its destination, it opens its door at its floor (see Cars "
                "and Redirect)."]

    def passenger_rules(self, spec, p):
        return ["A waiting passenger may also begin to wait again at its floor when a GOTO command gives it a new "
                "destination (see Redirect)."]

    def passenger_fields(self, spec, p):
        return ["`<gotos>` is the number of `GOTO` events of the passenger"]

    def extra_commands(self, gen, p, focus):
        commands = []
        for _ in range(gen.rnd.randint(1, 4) if focus else (1 if gen.chance(0.3) else 0)):
            call = gen.rnd.choice(gen.calls)
            name = gen.new_name() if gen.chance(0.1) else call.name
            # mostly while the passenger waits or rides, sometimes before its CALL or after it terminated
            tick = max(0, call.tick + (gen.rnd.randint(1, 8) if gen.chance(0.8) else gen.rnd.randint(-2, 20)))
            to = call.dest if gen.chance(0.1) else gen.floor()
            commands.append((tick, f"GOTO at={tick} name={name} to={to}"))
        return commands
