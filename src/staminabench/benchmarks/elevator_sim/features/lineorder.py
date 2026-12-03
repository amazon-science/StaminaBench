"""Lineorder (see engine/features/lineorder.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange

ORDERS = ("NEAR", "FAR", "LAST")
ORDER_SUMMARY = {
    "NEAR": "the passengers with the shortest trips",
    "FAR": "the passengers with the longest trips",
    "LAST": "the passengers who began to wait last",
}


def order_text(p) -> str:
    if p["order"] == "NEAR":
        return ("the passenger with the shortest trip first, where the trip of a waiting passenger is the distance "
                "between the floor where it waits and its destination; passengers with equally long trips go in "
                "waiting order, the smallest waiting number first")
    if p["order"] == "FAR":
        return ("the passenger with the longest trip first, where the trip of a waiting passenger is the distance "
                "between the floor where it waits and its destination; passengers with equally long trips go in "
                "waiting order, the smallest waiting number first")
    return "the passenger with the largest waiting number first, in the reverse of waiting order"


def vip_first(spec) -> bool:
    return spec.has("vip") and spec.param("vip", "mode") == "FIRST"


class LineorderDef(FeatureDef):
    NAME = "lineorder"
    TITLE = "Line order"
    ADDED = "The passengers of a floor now try to board a car in a line order instead of waiting order"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"order": rnd.choice(ORDERS)}

    def param_changes(self, spec, p, rnd):
        new = rnd.choice([v for v in ORDERS if v != p["order"]])
        return [ParamChange("order", new, f"In line order, {ORDER_SUMMARY[new]} now try to board first, instead of "
                                          f"{ORDER_SUMMARY[p['order']]}")]

    def section(self, spec, p):
        text = [f"The passengers who try to board an open car in a doors step do so in line order, instead of waiting "
                f"order: {order_text(p)}."]
        if vip_first(spec):
            text.append("With VIP passengers first (see VIP), line order replaces waiting order within each of the two "
                        "groups: first the VIP passengers try, in line order, and then the other passengers, in line "
                        "order.")
        text.append("Every rule of the other sections that speaks of the passengers after a passenger who tries to "
                    "board, or of the passengers who would try after it, means the passengers after it in this order. "
                    "Line order changes only the order of the tries: who may board a car, who has room and the "
                    "direction that a car with the direction `NONE` takes, that of the first passenger of the waiting "
                    "line who may board it (see Cars), do not change.")
        text.append("An overtake happens each time a passenger boards a car while passengers with smaller waiting "
                    "numbers still wait at that floor in the direction in which it waited: right after its `BOARD` "
                    "event, each passenger in the waiting line of that floor who waits in that direction and whose "
                    "waiting number is smaller than its waiting number counts one overtake. The passengers who "
                    "boarded before it are no longer in the waiting line and do not count. Overtakes are counted "
                    "for every `BOARD` event, whatever made the order of the tries.")
        return "\n\n".join([" ".join(text[:-1]), text[-1]])

    def boarding_rules(self, spec, p):
        return ["The tries are in line order instead of waiting order (see Line order)."]

    def report_lines(self, spec, p):
        return ["`OVERTAKES <n>`, where n is the number of overtakes (see Line order)."]
