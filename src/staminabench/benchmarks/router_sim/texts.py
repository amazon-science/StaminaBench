"""Small text helpers shared by the core sections (describe.py) and the features' texts."""

from typing import List


def and_list(items: List[str], word: str = "and") -> str:
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + f" {word} " + items[-1]


def quoted(items) -> List[str]:
    return [f"`{i}`" for i in items]


def ticks_text(n: int) -> str:
    return "1 tick" if n == 1 else f"{n} ticks"


def bytes_text(n: int) -> str:
    return "1 byte" if n == 1 else f"{n} bytes"


def packets_text(n: int) -> str:
    return "1 packet" if n == 1 else f"{n} packets"


def created_waiting(spec) -> List[str]:
    """The packets that the router creates and that wait in the ingress queue, by the features that are on."""
    made = []
    if spec.has("ttl") and spec.param("ttl", "reply") == "SEND":
        made.append("a reply (see Hop limits)")
    if spec.has("local") and spec.param("local", "echo") == "ECHO":
        made.append("an echo (see Local delivery)")
    if spec.has("blackhole") and spec.param("blackhole", "reply") == "SEND":
        made.append("an unreachable reply (see Null routes)")
    return made


RULE_KINDS = {"policy": ("scheduling policy", "Sending"), "drop": ("drop rule", "Queues"),
              "lookup": ("lookup rule", "Routes")}


def rule_in_force(spec, kind: str, name: str, meanwhile: str = "") -> str:
    """The sentence of a feature's section on its scheduling policy, drop rule or lookup rule `name` (`kind` is
    "policy", "drop" or "lookup"): it is in force and the core section gives its rules, or another one is in force,
    and then `meanwhile` says what the state of the section does."""
    what, section = RULE_KINDS[kind]
    current = {"policy": spec.policy, "drop": spec.drop, "lookup": spec.lookup}[kind]
    if current == name:
        return f"The {what} in force is `{name}`, and the {section} section gives its rules."
    text = f"The {what} in force is another one (see {section}), so the rules of `{name}` do not act."
    return text + (" " + meanwhile if meanwhile else "")


def router_creates(spec) -> bool:
    """Whether a feature of the spec creates packets."""
    return ((spec.has("ttl") and spec.param("ttl", "reply") == "SEND")
            or (spec.has("local") and spec.param("local", "echo") == "ECHO")
            or (spec.has("blackhole") and spec.param("blackhole", "reply") == "SEND")
            or any(spec.has(name) for name in ("mirror", "multicast", "fragment")))


def priority_changers(spec) -> List[str]:
    """The titles of the sections that are on and change the priority of a packet after its creation."""
    return [title for name, title in (("police", "Policing"), ("remark", "Priority marking"),
                                      ("boost", "Priority aging"))
            if spec.has(name) and (name != "police" or spec.param("police", "exceed") == "DEMOTE")]
