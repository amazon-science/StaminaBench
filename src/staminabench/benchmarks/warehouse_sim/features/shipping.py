"""Texts shared by the shipping features (carriers, packing, docks, minship): the checks that the shipping step makes
on an order before the check of one of them."""

from staminabench.benchmarks.warehouse_sim.texts import and_list


def together(name):
    """For kits and splitpick: their check keeps an order from shipping only when they ship TOGETHER, under the
    shipping rule PARTIAL (under COMPLETE, an order that the shipping rule lets ship passes it anyway)."""
    return lambda spec: spec.param(name, "ship") == "TOGETHER" and spec.ship == "PARTIAL"


# The checks of these features that keep an order from shipping, in the order in which the shipping step makes them
# after the shipping rule (can_ship, then ship_units, then ship_instead, each in registry order); the check of Docks
# comes after all of them. A check of another feature that keeps an order from shipping belongs here, at its place,
# with the condition on the spec under which it is in force.
CHECKS = (
    ("consolidate", "that its group lets ship (see Consolidation)", lambda spec: True),
    ("kits", "that its part lines let ship (see Kits)", together("kits")),
    ("minship", "that the minimum of Minimum shipments lets ship", lambda spec: True),
    ("splitpick", "that has picked units that are not held back (see Split tasks)", together("splitpick")),
    ("packing", "that is packed (see Packing)", lambda spec: True),
    ("carriers", "that the carriers let ship at this tick (see Carriers)", lambda spec: True),
)


def lets_ship(spec, before: str, last: str = "") -> str:
    """'that the shipping rule lets ship, ... and that ...': the checks of the features that are on and that the
    shipping step makes before the check of feature `before`, then the clause `last` when given."""
    names = [name for name, _, _ in CHECKS]
    upto = names.index(before) if before in names else len(names)
    clauses = ["that the shipping rule lets ship"] + [c for name, c, on in CHECKS[:upto]
                                                       if spec.has(name) and on(spec)]
    return and_list(clauses + ([last] if last else []))


# The features of the shipping batch whose checks can keep an order from shipping; the last of them that is on writes
# the sentence of the Shipping section on the order of all the checks.
WRITERS = ("carriers", "packing", "docks", "minship")


def order_rules(spec, name: str):
    """The sentence of the Shipping section on the order in which the checks are made, for feature `name`: it holds
    the sentence when it is the last feature of WRITERS that is on, else it is empty."""
    from staminabench.benchmarks.warehouse_sim.features import BY_NAME  # here, as the registry imports this module
    if name != [n for n in WRITERS if spec.has(n)][-1]:
        return []
    names = [n for n, _, on in CHECKS if spec.has(n) and on(spec)] + (["docks"] if spec.has("docks") else [])
    titles = [BY_NAME[n].TITLE for n in names]
    pickup = " This holds also at a tick that is not a pickup tick." if spec.has("carriers") else ""
    return [f"For each order that the shipping step reaches, the rules that can keep it from shipping are checked one "
            f"after another, in this order: the shipping rule, then the {'rule' if len(titles) == 1 else 'rules'} of "
            f"{and_list(titles)}. The first of these rules that keeps the order from shipping decides: the order does "
            "not ship in this step, only what that rule says is counted and written for it, and the rules after it "
            f"are not checked for it in this step.{pickup}"]
