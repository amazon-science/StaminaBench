"""Fatigue (see engine/features/fatigue.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange


def extra_text(p) -> str:
    if p["mode"] == "ONE":
        return "its remaining ticks are 1 more than they would be otherwise"
    n = p["tasks"]
    return (f"its remaining ticks are c − {n - 1} more than they would be otherwise, where c is its count at that "
            f"moment: 1 more with a count of {n}, 2 more with a count of {n + 1}, and so on")


class FatigueDef(FeatureDef):
    NAME = "fatigue"
    TITLE = "Fatigue"
    ADDED = "The pickers now tire after finishing several tasks, and then take longer to pick"

    def sample_params(self, spec, rnd):
        return {"tasks": rnd.randint(3, 6), "rest": rnd.randint(2, 4), "mode": rnd.choice(("ONE", "GROW"))}

    def param_changes(self, spec, p, rnd):
        tasks = rnd.choice([v for v in range(3, 7) if v != p["tasks"]])
        rest = rnd.choice([v for v in range(2, 5) if v != p["rest"]])
        return [
            ParamChange("mode", "GROW", "The extra ticks of a tired picker now grow with every task that it "
                                        "finishes") if p["mode"] == "ONE" else
            ParamChange("mode", "ONE", "A tired picker now takes 1 more tick, however many tasks it finished"),
            ParamChange("tasks", tasks, f"A picker now becomes tired after {tasks} tasks, instead of {p['tasks']}"),
            ParamChange("rest", rest, f"A picker is now rested after {rest} idle tally steps in a row, instead of "
                                      f"{p['rest']}"),
        ]

    def section(self, spec, p):
        n, rest = p["tasks"], p["rest"]
        batch = " Every task of a batch that it finishes counts (see Batching)." if spec.has("batching") else ""
        begins = "a task or a batch (see Batching)" if spec.has("batching") else "a task"
        came = []
        if spec.has("breaks"):
            came.append(("came back from its break in this step", "it was `AWAY` at the start of the step and is no "
                         "longer `AWAY` at this point" + (", also when it then went off duty in the same step and is "
                                                           "`OFF` at this point" if spec.has("shifts") else "")))
        if spec.has("shifts"):
            came.append(("came back on duty in this step", "it was `OFF` at the start of the step and is no longer "
                                                            "`OFF` at this point"))
        point = ("In the completion step, at the point that Ticks gives, the simulator takes the pickers one after "
                 "another in picker order. ")
        for k, (what, means) in enumerate(came):
            point += f"A picker that {what} is rested{' too' if k else ''}: {means}. "
        point += "Any other picker " if came else "A picker "
        point += (f"that is not tired and whose count is {n} or more becomes tired: the simulator writes `TIRED "
                  "<picker>`.")
        return "\n\n".join([
            "Each picker has a count, the number of tasks that it finished since it was last rested; at tick 0 the "
            f"count of every picker is 0, and every picker is rested.{batch} " + point,
            f"When a tired picker begins {begins}, {extra_text(p)}; a picker that is not tired takes the usual ticks.",
            "The idle streak of a picker is the number of tally steps in a row, up to the current one, in which it "
            "was `IDLE`. In the tally step, at the point that Ticks gives, the simulator takes the pickers one after "
            "another in picker order: the idle streak of an `IDLE` picker grows by 1, and that of a picker in any "
            f"other state becomes 0. A picker whose idle streak becomes {rest} is rested.",
            "When a picker is rested, its count becomes 0, and when it is tired, it is no longer tired and the "
            "simulator writes `RESTED <picker>`; a picker that is not tired is rested without an event.",
        ])

    def events(self, spec, p):
        return [Event("TIRED", "picker", "The picker became tired."),
                Event("RESTED", "picker", "The tired picker was rested.")]

    def pick_rules(self, spec, p):
        return ["A tired picker takes longer to pick (see Fatigue)."]

    def step_notes(self, spec, p):
        return {"COMPLETION": ["Then pickers become tired or are rested (see Fatigue)."],
                "TALLY": ["Then the idle streaks of the pickers change, and pickers are rested (see Fatigue)."]}

    def picker_report_fields(self, spec, p):
        return ["`<tired>` is the number of its `TIRED` events"]
