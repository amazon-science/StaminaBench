"""Tests of the weights of the change kinds, of removals that go with a policy switch, and of the text of Growing
time slices under MLFQ."""

import random

from kernel_sim_helpers import spec_of, with_features

from staminabench.benchmarks.kernel_sim.changes import (NUMBER_WEIGHT, PARAM_WEIGHT, apply_all, candidate_steps,
                                                        numeric, remove_feature_step, sample_changes, set_policy,
                                                        weighted_param_steps)
from staminabench.benchmarks.kernel_sim.features import BY_NAME, DEFS
from staminabench.benchmarks.kernel_sim.sampling import sample_initial_spec


def test_numbers_and_rules():
    assert numeric(3) and numeric((1, 2)) and numeric([[1, 2], (3,)])
    assert not numeric(True) and not numeric("HEAD") and not numeric(("MANUAL", "AUTO"))


def test_a_change_of_a_number_weighs_less_than_a_change_of_a_rule():
    rnd = random.Random(1)
    spec = with_features(spec_of(cpus=2), ["locktimeout", "rwlock"], rnd)
    weights = {step.summary.split(" now ")[0]: w for step, w in weighted_param_steps(spec, rnd)}
    assert weights["A process that blocks on an L instruction"] == NUMBER_WEIGHT
    assert weights["A read-write lock"] == PARAM_WEIGHT


def test_core_changes_keep_their_share():
    rnd = random.Random(2)
    spec = sample_initial_spec(rnd).set(cpus=2)
    spec = with_features(spec, [d.NAME for d in DEFS if d.available(spec)], rnd)
    spec = with_features(spec, [d.NAME for d in DEFS if d.available(spec)], rnd)
    candidates = candidate_steps(spec, rnd)
    core = sum(w for s, w in candidates if s.kind != "change_param")
    assert abs(core / sum(w for _, w in candidates) - 0.6) < 1e-9


def test_a_removal_goes_with_a_switch_to_another_policy_only():
    """The removal of a feature whose policies are not in force shares no entity with a switch to any policy but its
    own; the removal of the feature whose policy is in force switches the policy itself."""
    rnd = random.Random(3)
    spec = with_features(spec_of(cpus=2, policy="RR"), ["fair", "lottery"], rnd).set(policy="RR")
    removal = remove_feature_step(spec, "fair")
    for k in range(40):
        switch = set_policy(spec, random.Random(k))
        new = switch.summary.split("`")[3]
        assert bool(set(removal.entities) & set(switch.entities)) == (new == "FAIR")
    in_force = remove_feature_step(spec.set(policy="FAIR"), "fair")
    assert "policy" in in_force.entities
    assert apply_all(spec.set(policy="FAIR"), [in_force]).policy == "RR"


def test_most_turns_switch_the_policy():
    rnd = random.Random(4)
    spec = sample_initial_spec(rnd).set(cpus=2)
    spec = with_features(spec, [d.NAME for d in DEFS if d.available(spec)], rnd)
    spec = with_features(spec, [d.NAME for d in DEFS if d.available(spec)], rnd)
    switched = 0
    for k in range(6):
        turn = sample_changes(random.Random(k), spec.set(turn=30 + k), 10)
        assert len(turn.steps) == 10
        switched += turn.after.policy != spec.policy
        spec = turn.after
    assert switched >= 4


def test_growing_slices_under_mlfq_take_the_slice_by_priority():
    """Under MLFQ, L of Growing time slices is the slice of the level changed by Time slices by priority, as for every
    other policy."""
    rnd = random.Random(5)
    spec = with_features(spec_of(cpus=1), ["mlfq", "slices", "slicegrow"], rnd).set(policy="MLFQ")
    text = BY_NAME["slicegrow"].section(spec, spec.params("slicegrow"))
    assert ("the slice of the level that the process has at the moment of the check, and L is the length that Time "
            "slices by priority computes from that slice") in text
    plain = with_features(spec_of(cpus=1), ["mlfq", "slicegrow"], rnd).set(policy="MLFQ")
    assert "and L is that slice;" in BY_NAME["slicegrow"].section(plain, plain.params("slicegrow"))
