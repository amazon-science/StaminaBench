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


def stop_exceptions(spec) -> List[str]:
    """The rules of other sections that make a moving car stop at the floor that it reaches, whatever the rules that
    make a car go on there (in the engine, the hooks `on_reach` of Fire and Earthquake run before every `passes`)."""
    exceptions = []
    if spec.has("fire"):
        exceptions.append("a car under recall stops and opens its door at the recall floor as Fire says")
    if spec.has("earthquake"):
        exceptions.append("a car that a quake makes stop at the next floor it reaches stops there (see Earthquake)")
    return exceptions


# The sections whose rules take a hall call from its car whatever made the car keep it (in the engine, they call
# sim.unassign without looking at the state of the car): (feature, or "keep" for the rule of Cars on a car that closes
# its door with `keep` off, and the title of the section).
CALL_TAKERS = (("keep", "Cars"), ("express", "Express"), ("fussy", "Fussy passengers"), ("bypass", "Bypass"),
               ("reassign", "Reassign"), ("callage", "Call age"), ("repress", "Repress"), ("nightmode", "Night mode"))


def takes_calls(spec, name: str) -> bool:
    """Whether the rule of CALL_TAKERS of `name` that takes a call from its car is in force (the rule of Express on a
    car that closes its door is stated only with `keep` on, and Bypass and Night mode take calls only in one mode)."""
    if name == "keep":
        return not spec.keep
    if not spec.has(name):
        return False
    if name == "express":
        return spec.keep
    if name == "bypass":
        return spec.param("bypass", "calls") == "DROP"
    if name == "nightmode":
        return spec.param("nightmode", "calls") == "MOVE"
    return True


def still_lost(spec, names, whose: str, end: str = ".") -> str:
    """The sentence for calls that a car keeps while a rule holds it (`whose`: 'Its calls', 'These calls'): they can
    still lose their car by the rules of those sections of `names` (see CALL_TAKERS) that are in force, or ''. The
    rules of the commands that take the calls of a car (FIRE, SERVICE, ...) say so themselves."""
    titles = [title for name, title in CALL_TAKERS if name in names and takes_calls(spec, name)]
    if not titles:
        return ""
    return (f" {whose} can still lose their car by the rules of other sections that take a call from its car, as any "
            f"call can, such as those of {and_list(titles)}{end}")


# The rules of the Dispatch policy section that put some hall calls before the others, in registry order: (feature,
# the calls that the rule puts first, one such call, one call that is not such a call, whether a call is such a call).
# The engine applies the `call_order` hooks in registry order, each one a stable sort, so that each later rule decides
# first and the rules before it give the order within each of its two groups.
CALL_GROUPS = (
    ("vip", "the calls in which a VIP passenger waits", "", "", "a VIP passenger waits in either of them"),
    ("repress", "the pressed calls", "a pressed call", "a call that is not pressed", "either of them is pressed"),
    ("priority", "the priority calls", "a priority call", "a call that is not a priority call",
     "either of them is a priority call"),
    ("callage", "the urgent calls", "an urgent call", "a call that is not urgent", "either of them is urgent"),
    ("crowding", "the crowded calls", "a crowded call", "a call that is not crowded", "either of them is crowded"),
)


def later_groups(spec, name: str) -> str:
    """For the rule of feature `name` that puts some hall calls first: the sentence that says that the later such
    rules of the spec come on top of it, or '' when it has none."""
    names = [g[0] for g in CALL_GROUPS]
    later = [g for g in CALL_GROUPS[names.index(name) + 1:] if spec.has(g[0])]
    if not later:
        return ""
    _, _, one, other, _ = later[-1]
    whether = CALL_GROUPS[names.index(name)][4]
    return (f" Each rule below that puts {and_list([g[1] for g in later], 'or')} before the other calls comes on top "
            f"of this one in the same way, so that {one} goes before {other}, whether {whether} or not.")
