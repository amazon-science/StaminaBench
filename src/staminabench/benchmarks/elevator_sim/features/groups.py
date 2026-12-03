"""Groups (see engine/features/groups.py). The rules on the riders count of a car, which Groups and Wheelchair
share, are written by the first of the two that is on (`riders_count_rules`)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import and_list

MODES = ("SKIP", "BLOCK")


def counting_titles(spec):
    return [title for name, title in (("groups", "Groups"), ("wheelchair", "Wheelchair")) if spec.has(name)]


# For the rules that count the passengers who ride in a car, not its riders count, when the riders count is defined
EACH_ONCE = ("each passenger counted once, whatever number of riders it counts as in the riders count of the car "
             "(see Cars)")


def riders_count_rules(spec):
    """The sentences of the boarding paragraph of Cars on the riders count of a car and on room."""
    sections = and_list([f"the section {t}" for t in counting_titles(spec)], "or")
    rules = [f"Every passenger counts as a number of riders, 1 unless {sections} gives it another number, and the "
             "riders count of a car is the sum of the numbers of riders that its riders count as. In this paragraph, "
             f"the rule that a passenger boards when the car has fewer than {spec.capacity} riders is replaced by "
             "this one: a passenger who tries to board has room when the riders count of the car plus the number of "
             f"riders that the passenger counts as is at most {spec.capacity}, and it boards only when it has room. "
             "A passenger who has no room does not board and stays in the waiting line."]
    if spec.has("weights"):
        rules.append("Only a passenger who has room is weighed (see Weights): a passenger who has no room does not "
                     "board whatever its weight, and the rules of Weights on a passenger who does not fit do not apply "
                     "to it.")
    return rules


def riders_count_stop_rules(spec):
    if not spec.stop_any:
        return []
    return [f"In reason 3, the car has fewer than {spec.capacity} riders when its riders count, defined below, is "
            f"less than {spec.capacity}."]


def mode_text(p) -> str:
    if p["mode"] == "SKIP":
        return ("A passenger who tries to board and has no room stays in the waiting line, and the passengers who "
                "would try after it still try to board, each by the same rules.")
    return ("When a passenger who tries to board has no room, whether it is a group or not, it stays in the waiting "
            "line and the boarding of that car ends for that doors step: the passengers who would try after it do "
            "not try to board it, even those who would have room.")


class GroupsDef(FeatureDef):
    NAME = "groups"
    TITLE = "Groups"
    ADDED = "Passengers can now travel in groups, which take the room of several riders in a car"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        if p["mode"] == "SKIP":
            return [ParamChange("mode", "BLOCK", "When a passenger who tries to board a car has no room, the "
                                                 "boarding of that car now ends for that doors step")]
        return [ParamChange("mode", "SKIP", "When a passenger who tries to board a car has no room, the passengers "
                                            "after it now still try to board")]

    def section(self, spec, p):
        c = spec.capacity
        text = [
            "A passenger whose CALL command has the key `group=<k>` is a group of k: it travels with k − 1 "
            "companions, who are not passengers. The companions wait, board, ride and alight together with the "
            "passenger. They have no names, events or report lines of their own, and every rule on the passenger "
            "holds for the whole group. A passenger whose command has no key `group` travels alone.",
            f"A group of k counts as k riders in the riders count of a car (see Cars), or as {c} riders when k is "
            f"more than {c}, so that a group always has room in a car with no riders. {mode_text(p)}",
        ]
        if spec.has("wheelchair"):
            text[1] += " A group that is also a wheelchair passenger counts as the section Wheelchair says."
        if spec.has("weights"):
            text.append("The weight of a group of k (see Weights) is k times the value of its key `kg`, or k times "
                        "the default weight when its command has no key `kg`, but at most the load limit: when that "
                        "product is more than the load limit, the weight of the group is the load limit. This "
                        "weight counts in the load of a car while the group rides it.")
        return "\n\n".join(text)

    def call_keys(self, spec, p):
        return [("group=<k>", "The key `group`, when present, is 2 or 3 (see Groups).")]

    def boarding_rules(self, spec, p):
        return riders_count_rules(spec)

    def stop_rules(self, spec, p):
        return riders_count_stop_rules(spec)

    def car_fields(self, spec, p):
        return ["`<people>` is the number of people who boarded the car: each `BOARD` event of a group of k adds k, "
                "companions included, and each other `BOARD` event adds 1"]

    def call_fields(self, gen, p, name, focus):
        if gen.chance(0.5 if focus else 0.2):
            return [f"group={gen.rnd.choice((2, 2, 3))}"]
        return []
