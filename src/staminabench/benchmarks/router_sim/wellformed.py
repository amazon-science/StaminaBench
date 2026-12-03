"""The check that a workload file keeps the promises of the Workload file section, which the agent reads.

The command syntax comes from the rendered section itself, so the check follows the text and not the generator. The
value rules are those that the section states for the keys: `check_workload` raises an AssertionError that names the
line that breaks one of them. A feature that adds a placeholder kind (`<kind>` in its syntax) adds its rule to
`check_value`, and the rules on its keys that the Workload file section states.
"""

import re
from typing import Dict, List, Tuple

from staminabench.benchmarks.router_sim.describe import workload as workload_text
from staminabench.benchmarks.router_sim.spec import RouterSpec

# command -> (required keys, optional keys), each key -> its placeholder such as `tick`
Syntax = Dict[str, Tuple[Dict[str, str], Dict[str, str]]]

BULLET = re.compile(r"^- `([A-Z]+)((?: \[?[a-z]+=<[a-z]+>\]?)*)`:")
KEY = re.compile(r"(\[?)([a-z]+)=<([a-z]+)>\]?")
WORD = re.compile(r"[a-z]+")
NUMBER = re.compile(r"0|[1-9][0-9]*")
PORT = re.compile(r"P[1-4]")
AT_LEAST_ONE = ("size", "ttl", "ticks", "metric", "bytes")


def syntax_of(spec: RouterSpec) -> Syntax:
    syntax = {}
    for line in workload_text(spec).splitlines():
        m = BULLET.match(line)
        if m is None:
            continue
        required, optional = {}, {}
        for bracket, key, kind in KEY.findall(m.group(2)):
            (optional if bracket else required)[key] = kind
        syntax[m.group(1)] = (required, optional)
    assert {"PACKET", "ROUTE", "END"} <= set(syntax), "the Workload file section lost a core command"
    return syntax


def number(value: str, line: str) -> int:
    assert NUMBER.fullmatch(value), f"not a number without leading zeros: {line}"
    return int(value)


def address(value: str, line: str) -> int:
    parts = value.split(".")
    assert len(parts) == 4, f"not an address: {line}"
    octets = [number(part, line) for part in parts]
    assert all(o <= 255 for o in octets), f"an address part above 255: {line}"
    a, b, c, d = octets
    return (a << 24) | (b << 16) | (c << 8) | d


def network(value: str, line: str) -> None:
    assert value.count("/") == 1, f"not a network: {line}"
    text, length_text = value.split("/")
    net, length = address(text, line), number(length_text, line)
    assert length <= 32, f"a network length above 32: {line}"
    assert length == 32 or net & ((1 << (32 - length)) - 1) == 0, f"host bits in a network: {line}"


def check_value(key: str, kind: str, value: str, fields: Dict[str, str], line: str) -> None:
    if kind in ("tick", "bytes", "number", "prio", "ticks"):
        n = number(value, line)
        assert key not in AT_LEAST_ONE or n >= 1, f"`{key}` below 1: {line}"
        assert kind != "prio" or 1 <= n <= 3, f"bad prio: {line}"
        assert key != "vlan" or 1 <= n <= 3, f"bad vlan: {line}"
        assert key != "due" or n > int(fields["at"]), f"`due` not after `at`: {line}"
    elif kind == "port":
        assert PORT.fullmatch(value), f"bad port: {line}"
    elif kind == "address":
        address(value, line)
    elif kind == "network":
        network(value, line)
    elif kind == "word":
        assert WORD.fullmatch(value), f"not a word of lowercase letters: {line}"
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
