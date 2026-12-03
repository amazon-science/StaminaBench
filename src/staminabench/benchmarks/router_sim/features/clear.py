"""Clearing counts (see engine/features/clear.py)."""

from staminabench.benchmarks.router_sim.engine.features.clear import COUNTS, KEPT
from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list


def field_names(d, spec, p):
    """The names of the PORT fields of feature `d`, such as `<spoofed>`."""
    return [f.split(" ", 1)[0] for f in d.port_report_fields(spec, p)]


class ClearDef(FeatureDef):
    NAME = "clear"
    TITLE = "Clearing counts"
    ADDED = "The counts of the PORT line of a port can now be set back to 0, with CLEAR commands"

    def sample_params(self, spec, rnd):
        return {"fields": rnd.choice(("CORE", "ALL")), "when": rnd.choice(("NOW", "TALLY"))}

    def param_changes(self, spec, p, rnd):
        fields = "ALL" if p["fields"] == "CORE" else "CORE"
        when = "TALLY" if p["when"] == "NOW" else "NOW"
        return [
            ParamChange("fields", fields,
                        "A CLEAR command now also sets back to 0 the counts that other sections add to the PORT line"
                        if fields == "ALL" else
                        "A CLEAR command now sets back to 0 only the received, sent, bytes, dropped and busy counts "
                        "of the PORT line"),
            ParamChange("when", when,
                        "A CLEAR command now clears its port at the end of the tally step of its tick, instead of at "
                        "once" if when == "TALLY" else
                        "A CLEAR command now clears its port at once, instead of at the end of the tally step of its "
                        "tick"),
        ]

    def others(self, spec):
        """The PORT fields of the other features of the spec that a clear sets back to 0 under ALL, with the titles of
        their sections, and those that keep their values (of the features that this section knows)."""
        from staminabench.benchmarks.router_sim.features import active  # the registry imports this module
        counted, kept = [], []
        for d, q in active(spec):
            if d.NAME == self.NAME or (d.NAME not in COUNTS and d.NAME not in KEPT):
                continue
            places = COUNTS.get(d.NAME, ())
            names = field_names(d, spec, q)
            counted += [names[k] for k in places]
            kept += [n for k, n in enumerate(names) if k not in places]
        return counted, kept

    def when_text(self, spec, p) -> str:
        if p["when"] == "NOW":
            return ("Otherwise the command clears the port at once, when it takes effect, whatever the state of the "
                    "port: the simulator writes `CLEARED <port>`, and the counts of the port are set back to 0.")
        tick = ", also after the `TICK` event (see Timeline)" if spec.has("timeline") else ""
        return ("Otherwise the port is cleared at the end of the tally step of the same tick, after every other rule "
                f"of that step and its events{tick}, whatever the state of the port then. At that moment, the ports "
                "that the CLEAR commands of the tick named are cleared one after another in port order, each port "
                "once, even when several commands of the tick named it: for each port, the simulator writes `CLEARED "
                "<port>`, and the counts of the port are set back to 0.")

    def counts_text(self, spec, p) -> str:
        core = "the fields received, sent, bytes, dropped and busy of its PORT line"
        if p["fields"] == "CORE":
            return (f"The counts of a port are {core}. The fields that other sections add to the PORT line are not "
                    "counts here, whatever they count, and a clear leaves them as they are.")
        counted, kept = self.others(spec)
        if not counted:
            return (f"The counts of a port are {core}, and the fields that count things in the part of the PORT line "
                    "that other sections add. The other fields of the PORT line keep their values.")
        text = (f"The counts of a port are {core}, and these fields that other sections add to it: "
                f"{and_list(counted)} (see Report). The other fields that other sections add to the PORT line keep "
                "their values")
        if kept:
            text += f": {and_list(kept)}"
        return text + "."

    def after_text(self, p) -> str:
        if p["when"] == "NOW":
            return (", also later in the tick of the clear: the packets of the later commands of that tick, the "
                    "drops and the sending of the later steps of that tick, and its tally step count")
        return (": nothing of the tick of the clear counts, as the clear comes after its tally step, and the next "
                "tick is the first one that counts")

    def section(self, spec, p):
        return "\n\n".join([
            "A `CLEAR` command names a port. When the router lacks that port, the command does nothing but write "
            "`CLEAR_FAILED <port>`, with the port of the command. " + self.when_text(spec, p),
            self.counts_text(spec, p) + " Once a count is set back to 0, it grows again by the same rules as "
            "before, so that at the end of the run it gives only what happened after the last clear of the port"
            + self.after_text(p) + ". Each count grows at the moment of what it counts: a packet that the port began "
            "to send before a clear and sends after it counts in the sent and bytes fields.",
            "A clear changes only the PORT line of its port: no rule of the simulator reads these counts, so a clear "
            "changes no state of a port or a packet, no event but its own, and no other line of the report. The "
            "field `<cleared>` of the PORT line is the tick of the last clear of the port, or `-` when the port was "
            "never cleared.",
        ])

    def step_notes(self, spec, p):
        if p["when"] == "TALLY":
            return {"TALLY": ["Then the ports that the CLEAR commands of tick t named are cleared (see Clearing "
                              "counts)."]}
        return {}

    def commands(self, spec, p):
        return ["`CLEAR at=<tick> port=<port>`: the counts of the port are set back to 0 (see Clearing counts)."]

    def events(self, spec, p):
        return [Event("CLEARED", "port", "The counts of the port were set back to 0 (see Clearing counts)."),
                Event("CLEAR_FAILED", "port", "A CLEAR command named a port that the router lacks.")]

    def port_report_fields(self, spec, p):
        return ["`<cleared>` is the tick of the last clear of the port, or `-` when it was never cleared; the counts "
                "of a port that was cleared give only what happened after its last clear (see Clearing counts)"]

    def extra_commands(self, gen, p, focus):
        n = gen.rnd.randint(2, 4) if focus else gen.rnd.choice((0, 1, 1, 2))
        commands = []
        for _ in range(n):
            tick = gen.rnd.randint(0, min(gen.end - 1, 18))
            commands.append((tick, f"CLEAR at={tick} port={gen.port()}"))
        return commands
