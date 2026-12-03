"""The check that a workload file keeps the promises of the Workload file section, which the agent reads.

The command syntax comes from the rendered section itself, so the check follows the text and not the generator. The
value rules are those that the section states for the keys: `check_workload` raises an AssertionError that names the
line that breaks one of them.
"""

import re
from typing import Dict, List, Tuple

from staminabench.benchmarks.warehouse_sim.describe import workload as workload_text
from staminabench.benchmarks.warehouse_sim.spec import WarehouseSpec

# command -> (required keys, optional keys), each key -> its placeholder such as `tick`
Syntax = Dict[str, Tuple[Dict[str, str], Dict[str, str]]]

BULLET = re.compile(r"^- `([A-Z]+)((?: \[?[a-z]+=<[a-z]+>\]?)*)`:")
KEY = re.compile(r"(\[?)([a-z]+)=<([a-z]+)>\]?")
WORD = re.compile(r"[a-z]+")
NUMBER = re.compile(r"0|[1-9][0-9]*")
PICKER = re.compile(r"P[1-4]")
AT_LEAST_ONE = ("qty", "ticks", "lot")
AFTER_AT = ("exp", "due", "eta")


def syntax_of(spec: WarehouseSpec) -> Syntax:
    syntax = {}
    for line in workload_text(spec).splitlines():
        m = BULLET.match(line)
        if m is None:
            continue
        required, optional = {}, {}
        for bracket, key, kind in KEY.findall(m.group(2)):
            (optional if bracket else required)[key] = kind
        syntax[m.group(1)] = (required, optional)
    assert {"RECEIVE", "ORDER", "END"} <= set(syntax), "the Workload file section lost a core command"
    return syntax


def number(value: str, line: str) -> int:
    assert NUMBER.fullmatch(value), f"not a number without leading zeros: {line}"
    return int(value)


def check_list(value: str, line: str) -> List[str]:
    """`<item>:<units>,...` with 1 to 3 parts, distinct items and 1 unit or more each; returns the items."""
    parts = [part.split(":") for part in value.split(",")]
    assert 1 <= len(parts) <= 3 and all(len(p) == 2 for p in parts), f"bad list: {line}"
    items = [item for item, _ in parts]
    assert all(WORD.fullmatch(item) for item in items) and len(set(items)) == len(items), f"bad items: {line}"
    assert all(number(units, line) >= 1 for _, units in parts), f"a part of 0 units: {line}"
    return items


def check_value(key: str, kind: str, value: str, fields: Dict[str, str], line: str) -> None:
    if kind in ("tick", "units", "ticks", "number", "prio"):
        n = number(value, line)
        assert key not in AT_LEAST_ONE or n >= 1, f"`{key}` below 1: {line}"
        assert key not in AFTER_AT or n > int(fields["at"]), f"`{key}` not after `at`: {line}"
        assert kind != "prio" or 1 <= n <= 3, f"bad prio: {line}"
    elif kind in ("item", "order", "customer", "kit"):
        assert WORD.fullmatch(value), f"not a word of lowercase letters: {line}"
    elif kind == "picker":
        assert PICKER.fullmatch(value), f"bad picker: {line}"
    elif kind == "result":
        assert value in ("pass", "fail"), f"bad qc: {line}"
    elif kind in ("lines", "parts"):
        check_list(value, line)
    else:
        raise AssertionError(f"no rule for the placeholder <{kind}> of `{key}`: {line}")


def check_line(syntax: Syntax, line: str) -> Tuple[str, Dict[str, str]]:
    assert line == " ".join(line.split()) and line, f"not tokens separated by single spaces: {line!r}"
    name, *pairs = line.split(" ")
    assert name in syntax, f"undocumented command: {line}"
    assert all("=" in pair for pair in pairs), f"a token without `=`: {line}"
    keys = [pair.split("=", 1)[0] for pair in pairs]
    assert len(set(keys)) == len(keys), f"a repeated key: {line}"
    required, optional = syntax[name]
    assert set(required) <= set(keys) <= set(required) | set(optional), f"keys differ from the syntax: {line}"
    fields = dict(pair.split("=", 1) for pair in pairs)
    for key, value in fields.items():
        check_value(key, {**required, **optional}[key], value, fields, line)
    return name, fields


def check_workload(syntax: Syntax, lines: List[str]) -> None:
    commands = [check_line(syntax, line) for line in lines]
    ats = [int(fields["at"]) for _, fields in commands]
    assert ats == sorted(ats), "the lines are not sorted by `at`"
    assert [name for name, _ in commands].count("END") == 1 and commands[-1][0] == "END", "END is not the last line"
    assert all(at < ats[-1] for at in ats[:-1]), "a command at or after the END command"
    orders = [fields["name"] for name, fields in commands if name == "ORDER"]
    assert len(set(orders)) == len(orders), "two ORDER commands have the same name"
    received = {fields["item"] for name, fields in commands if name == "RECEIVE"}
    kits = {fields["item"] for name, fields in commands if name == "KIT"}
    parts = {item for name, fields in commands if name == "KIT" for item in check_list(fields["parts"], "KIT")}
    assert not kits & (received | parts), "a kit that a RECEIVE command names or that is a part of a kit"
    assert not kits & {fields["item"] for name, fields in commands if name == "EXPECT"}, "an EXPECT of a kit"
