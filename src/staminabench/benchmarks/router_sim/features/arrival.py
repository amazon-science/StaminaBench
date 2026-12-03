"""The rules that act right after the ARRIVE event of a packet: their order and the sentence that each of their
sections writes on its place in it. They act in registry order, but the check of the link (linkdown) comes first."""

from staminabench.benchmarks.router_sim.spec import RouterSpec
from staminabench.benchmarks.router_sim.texts import and_list

# (feature, the title of its section), in registry order
ARRIVAL_RULES = (("dedup", "Duplicates"), ("shun", "Shunning"), ("ingresscap", "Ingress limits"),
                 ("ratelimit", "Source limits"), ("remark", "Priority marking"), ("vlan", "VLANs"))


def acts_on_arrival(spec: RouterSpec, name: str) -> bool:
    if name == "remark":
        return spec.has("remark") and spec.param("remark", "when") == "ARRIVAL"
    return spec.has(name)


def arrival_place(spec: RouterSpec, name: str) -> str:
    """When the arrival rule of feature `name` acts: right after the ARRIVE event, after the arrival rules before it
    that are on, and after the drops NOPORT and DOWN."""
    names = [n for n, _ in ARRIVAL_RULES]
    before = [title for n, title in ARRIVAL_RULES[:names.index(name)] if acts_on_arrival(spec, n)]
    text = "This happens right after the `ARRIVE` event of the packet"
    if len(before) == 1:
        text += f", after the rule of the section {before[0]} that acts then, and only when it did not drop the packet"
    elif before:
        text += (f", after the rules of the sections {and_list(before)} that act then, in this order, and only when "
                 "none of them dropped the packet")
    text += "."
    if spec.has("linkdown"):
        return text + (" A packet that is dropped with the reason `NOPORT`, or that arrives on a port that is `DOWN` "
                       "and is dropped with the reason `DOWN` (see Link failures), is dropped before that, so that "
                       "this rule does not see it.")
    return text + (" A packet that is dropped with the reason `NOPORT` is dropped before that, so that this rule does "
                   "not see it.")
