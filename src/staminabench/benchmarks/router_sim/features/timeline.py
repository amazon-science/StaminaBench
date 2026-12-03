"""Timeline (see engine/features/timeline.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange

LINE = "`TIMELINE <lines> <peak> <peaktick>`"


class TimelineDef(FeatureDef):
    NAME = "timeline"
    TITLE = "Timeline"
    ADDED = ("The event log now has a timeline: `TICK` events at the end of tally steps with the counts of the "
             "packets that are waiting, queued and being sent, and the report a TIMELINE line")

    def sample_params(self, spec, rnd):
        return {"when": rnd.choice(("ACTIVE", "CHANGE")), "unit": rnd.choice(("PACKETS", "BYTES"))}

    def param_changes(self, spec, p, rnd):
        when = "CHANGE" if p["when"] == "ACTIVE" else "ACTIVE"
        unit = "BYTES" if p["unit"] == "PACKETS" else "PACKETS"
        return [
            ParamChange("when", when,
                        "A `TICK` event is now written at the end of every tally step whose counts differ from those "
                        "of the last `TICK` event, instead of at every tick with an ARRIVE, DROP or SENT event"
                        if when == "CHANGE" else
                        "A `TICK` event is now written at the end of the tally step of every tick with an ARRIVE, "
                        "DROP or SENT event, instead of when the counts differ from those of the last `TICK` event"),
            ParamChange("unit", unit,
                        "The counts of `TICK` events now give the bytes of the packets, instead of their number"
                        if unit == "BYTES" else
                        "The counts of `TICK` events now give the number of the packets, instead of their bytes"),
        ]

    def counts_text(self, spec, p) -> str:
        if p["unit"] == "PACKETS":
            text = ("waiting is the number of packets that are `WAITING`, queued the number of packets that are "
                    "`QUEUED` and sending the number of packets that are `SENDING`, at that moment.")
        else:
            text = ("waiting is the sum of the sizes of the packets that are `WAITING`, queued the sum of the sizes "
                    "of the packets that are `QUEUED` and sending the sum of the sizes of the packets that are "
                    "`SENDING`, at that moment, each size as it is at that moment. A state that no packet is in "
                    "gives 0.")
        text += " A packet in any other state counts in none of them"
        if spec.has("arp"):
            text += ", such as a packet that is `PARKED` (see Neighbor resolution)"
        return text + "."

    def when_text(self, spec, p) -> str:
        if p["when"] == "ACTIVE":
            other = " or `DELIVER` (see Local delivery)" if spec.has("local") else ""
            other += " or `LOST` (see Noisy links)" if spec.has("noise") else ""
            other += (" or `DEFER` (see Half duplex)" if spec.has("halfduplex")
                      and spec.param("halfduplex", "mode") == "DEFER" else "")
            aged = (", a `DROP` event of the tally step itself included, such as a drop for the wait of a packet "
                    "(see Queue aging)" if spec.has("aging") else "")
            return ("Tick t is active when the simulator wrote at least one `ARRIVE`, `DROP` or `SENT` event with "
                    "tick t before the counts of its tally step are taken, in any step of the tick"
                    f"{aged}, whatever rule wrote it and whatever the reason of a `DROP` event. The events of other "
                    f"sections do not make a tick active, even when they are about packets{other}. At the end of the "
                    "tally step of an active tick, the simulator writes `TICK <waiting> <queued> <sending>`, with the "
                    "three counts, also when they are all 0, and at the end of the tally step of a tick that is not "
                    "active, it writes nothing.")
        return ("At the end of the tally step of tick t, the simulator writes `TICK <waiting> <queued> <sending>`, "
                "with the three counts, when at least one of them differs from the same count of the last `TICK` "
                "event of the run, and it writes nothing when all three equal them. Before the first `TICK` event, "
                "the counts are compared with 0, 0 and 0, so the first `TICK` event comes at the end of the first "
                "tally step at which a count is not 0. Only the counts matter, not the events of the tick.")

    def section(self, spec, p):
        clears = (", but before the clears of that step (see Clearing counts)"
                  if spec.has("clear") and spec.param("clear", "when") == "TALLY" else "")
        return "\n\n".join([
            "At the end of the tally step of every tick t, after every other rule of that step and its events"
            + clears + ", the simulator counts the packets in the router: " + self.counts_text(spec, p),
            self.when_text(spec, p) + " The simulation ends at the end check of the tick of the END command, so that "
            "tick has no tally step and no `TICK` event.",
            f"The report has the line {LINE}, where lines is the number of `TICK` events of the run, peak the "
            "largest total of a `TICK` event, its waiting plus its queued plus its sending, and peaktick the tick of "
            "the first `TICK` event whose total is peak. When the run has no `TICK` event, the line is `TIMELINE 0 0 "
            "-`.",
        ])

    def events(self, spec, p):
        what = "packets" if p["unit"] == "PACKETS" else "bytes of the packets"
        return [Event("TICK", "waiting, queued, sending",
                      f"The {what} that are waiting, queued and being sent at the end of the tally step (see "
                      "Timeline).")]

    def step_notes(self, spec, p):
        return {"TALLY": ["Then the packets in the router are counted for the timeline (see Timeline)."]}

    def report_lines(self, spec, p):
        return [f"{LINE}, with the number of `TICK` events, their largest total and its tick (see Timeline)."]
