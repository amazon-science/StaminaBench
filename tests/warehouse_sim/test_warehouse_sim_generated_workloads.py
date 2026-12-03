"""Tests that generated workloads keep the promises of the Workload file section.

No generated command repeats a key, such as `qc=pass qc=fail` in a RECEIVE line. more_lots, which smalllot, largelot
and fitlot use, splits a receipt into two lines, and each line must have its own list of tokens, or the second line
would carry the keys of both lots. Every generated workload passes the check of wellformed.py, which also rejects a
RECEIVE command of a kit item, such as a workload in focus of splitpick could otherwise hold.
"""

import random
from collections import Counter

import pytest

from staminabench.benchmarks.warehouse_sim.changes import add_feature_step, apply_all
from staminabench.benchmarks.warehouse_sim.features import DEFS
from staminabench.benchmarks.warehouse_sim.sampling import sample_initial_spec
from staminabench.benchmarks.warehouse_sim.sessions import flavors, generate_workload
from staminabench.benchmarks.warehouse_sim.wellformed import check_workload, syntax_of
from warehouse_sim_helpers import spec_of, with_features


def random_spec(rnd: random.Random):
    """A spec with a random share of the catalog on, the whole catalog a third of the time."""
    spec = sample_initial_spec(rnd)
    share = rnd.choice((0.3, 0.6, 1.0))
    for d in DEFS:
        if rnd.random() < share and not spec.has(d.NAME) and d.available(spec):
            spec = apply_all(spec, [add_feature_step(spec, d.NAME, rnd)])
    return spec


def repeated_keys(line: str):
    keys = Counter(token.split("=", 1)[0] for token in line.split()[1:])
    return [key for key, n in keys.items() if n > 1]


@pytest.mark.parametrize("lots", ["smalllot", "largelot", "fitlot"])
def test_split_receipts_do_not_share_their_keys(lots):
    rnd = random.Random(17)
    for _ in range(8):
        spec = with_features(spec_of(), [lots, "quarantine", "expiry", "fefo"], rnd)
        for _ in range(60):
            for line in generate_workload(spec, rnd, (lots,)):
                assert not repeated_keys(line), line


def test_no_generated_command_repeats_a_key():
    rnd = random.Random(1700)
    for _ in range(60):
        spec = random_spec(rnd)
        for focus in [()] + flavors(spec):
            for line in generate_workload(spec, rnd, focus):
                assert not repeated_keys(line), line


def test_generated_workloads_keep_the_promises_of_the_workload_file_section():
    rnd = random.Random(1701)
    for _ in range(60):
        spec = random_spec(rnd)
        syntax = syntax_of(spec)
        names = [d.NAME for d in DEFS if spec.has(d.NAME)]
        focuses = [()] + flavors(spec) + [tuple(rnd.sample(names, 2)) for _ in range(10) if len(names) >= 2]
        for focus in focuses:
            check_workload(syntax, generate_workload(spec, rnd, focus))


def test_splitpick_never_receives_a_kit():
    rnd = random.Random(1702)
    for _ in range(20):
        spec = with_features(spec_of(), ["kits", "splitpick"], rnd)
        syntax = syntax_of(spec)
        for _ in range(100):
            check_workload(syntax, generate_workload(spec, rnd, ("splitpick",)))


def test_the_check_rejects_a_repeated_key():
    spec = with_features(spec_of(), ["quarantine"], random.Random(0))
    with pytest.raises(AssertionError, match="repeated key"):
        check_workload(syntax_of(spec), ["RECEIVE at=9 item=hinge qty=3 qc=pass qc=fail", "END at=20"])


def test_the_check_rejects_a_received_kit():
    spec = with_features(spec_of(), ["kits"], random.Random(0))
    with pytest.raises(AssertionError, match="kit"):
        check_workload(syntax_of(spec), ["KIT at=0 item=starter parts=bolt:1", "RECEIVE at=1 item=starter qty=2",
                                         "END at=20"])
