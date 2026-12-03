#!/usr/bin/env python3
"""An equal split of a `<=` sum threshold sums back under the threshold.

`_sum_share_at_most` steps the float quotient down until n copies fit. `_fix_sum_prereq_values`
raises when its clamp leaves the guard unsatisfied.
"""
import math
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import (
    IR, EntityDef, FieldDef, ListType, RefType,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
    Aggregate, Comparison, Literal, CompOp,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir import test_model as tm

THRESHOLD = 500000.0
SALARY_MIN, SALARY_MAX = 0.0, 1000000.0
COUNT_MIN = 5
# 7 and 14 are the small n where n copies of 500000.0 / n overshoot.
OVERSHOOTING_N = [7, 14]
UPPER_OPS = [CompOp.LT, CompOp.LTE]


def _ir(minimum=SALARY_MIN, maximum=SALARY_MAX, field_type="float"):
    """A Production owning a list of Cast members, summed over salary."""
    cast = EntityDef(
        name="Cast",
        fields={
            "id": FieldDef(name="id", type="string", primary=True),
            "salary": FieldDef(name="salary", type=field_type, required=True,
                               minimum=minimum, maximum=maximum),
        },
    )
    production = EntityDef(
        name="Production",
        fields={
            "id": FieldDef(name="id", type="string", primary=True),
            "cast_members": FieldDef(
                name="cast_members",
                type=ListType(of=RefType(entity="Cast")),
            ),
        },
    )
    ir = IR(schema_version="1", name="t", enums={},
            entities={"Cast": cast, "Production": production}, analytics=[])
    return ir, production


def _sum_guard(op, threshold=THRESHOLD):
    return Comparison(
        left=Aggregate(func="sum", list_field="cast_members",
                       ref_entity="Cast", value_field="salary"),
        op=op,
        right=Literal(value=threshold),
    )


def _count_guard(op, threshold):
    return Comparison(
        left=Aggregate(func="count", list_field="cast_members", ref_entity="Cast"),
        op=op,
        right=Literal(value=threshold),
    )


def _members(conditions, satisfying=True, minimum=SALARY_MIN, maximum=SALARY_MAX,
             field_type="float"):
    """The `salary` values of the prereq members built for these guards, after the sum fix pass."""
    ir, production = _ir(minimum, maximum, field_type)
    conds = tuple(conditions)
    steps = tm._build_prereq_steps(conds, production, ir, satisfying=satisfying,
                                   count_limits=tm._extract_count_limits(conds))
    prereqs_raw = [(ep, data, lf, rid) for ep, data, lf, rid in steps]
    tm._fix_sum_prereq_values(prereqs_raw, conds, ir)
    return [data["salary"] for _, data, _, _ in prereqs_raw if "salary" in data]


def _holds(op, total, threshold=THRESHOLD):
    return {
        CompOp.GT: total > threshold,
        CompOp.GTE: total >= threshold,
        CompOp.EQ: total == threshold,
        CompOp.LT: total < threshold,
        CompOp.LTE: total <= threshold,
    }[op]


def test_count_at_least_5_and_sum_at_most_500000_are_satisfiable():
    """`count >= 5` and `sum <= 500000.0` together get a seed that satisfies both."""
    members = _members([_count_guard(CompOp.GTE, COUNT_MIN), _sum_guard(CompOp.LTE)])
    assert len(members) >= COUNT_MIN, f"{len(members)} members does not satisfy count >= {COUNT_MIN}"
    assert _holds(CompOp.LTE, sum(members)), (
        f"sum({members})={sum(members)!r} does not satisfy <= {THRESHOLD}"
    )


@pytest.mark.parametrize("n", OVERSHOOTING_N)
def test_an_equal_share_sums_under_the_threshold_at_an_overshooting_divisor(n):
    """Test `_sum_share_at_most` directly at the divisors where the naive quotient overshoots."""
    share = tm._sum_share_at_most(THRESHOLD, n)
    assert sum([share] * n) <= THRESHOLD, (
        f"{n} x {share!r} sums to {sum([share] * n)!r}, over {THRESHOLD}"
    )


@pytest.mark.parametrize("n", OVERSHOOTING_N)
def test_the_share_is_only_nudged_not_slashed(n):
    """A share far below the quotient would weaken the happy path it seeds."""
    share = tm._sum_share_at_most(THRESHOLD, n)
    exact = THRESHOLD / n
    assert share <= exact
    # The share is at most a handful of representable floats below the quotient.
    stepped = exact
    for _ in range(8):
        if stepped == share:
            break
        stepped = math.nextafter(stepped, float("-inf"))
    assert stepped == share, f"{share!r} is more than 8 floats below {exact!r}"


@pytest.mark.parametrize("n", range(1, 21))
def test_no_divisor_up_to_twenty_overshoots(n):
    """The searched prereq count can ask for any n in this range."""
    share = tm._sum_share_at_most(THRESHOLD, n)
    assert sum([share] * n) <= THRESHOLD


def test_a_non_overshooting_divisor_keeps_the_exact_quotient():
    """Where the naive share is already correct, it is returned unchanged."""
    assert tm._sum_share_at_most(THRESHOLD, 5) == THRESHOLD / 5


def test_an_int_threshold_is_unaffected():
    """Integer thresholds that do not divide into exact floats are handled the same way."""
    for n in range(1, 21):
        share = tm._sum_share_at_most(500000, n)
        assert sum([share] * n) <= 500000


@pytest.mark.parametrize("op", UPPER_OPS)
@pytest.mark.parametrize("n", OVERSHOOTING_N)
def test_sum_target_values_satisfies_an_upper_bound_at_an_overshooting_divisor(op, n):
    """Test both upper-bound operators through the target-value helper the generator calls."""
    values = tm._sum_target_values(op, THRESHOLD, n=n, satisfying=True)
    assert len(values) == n
    assert _holds(op, sum(values)), (
        f"sum({values})={sum(values)!r} does not satisfy {op.value} {THRESHOLD}"
    )


@pytest.mark.parametrize("n", OVERSHOOTING_N)
def test_violating_an_upper_bound_is_unaffected(n):
    """Overshooting is the goal when violating."""
    for op in UPPER_OPS:
        values = tm._sum_target_values(op, THRESHOLD, n=n, satisfying=False)
        assert not _holds(op, sum(values)), (
            f"sum({values})={sum(values)!r} satisfies {op.value} {THRESHOLD} instead of violating it"
        )


@pytest.mark.parametrize("op", [CompOp.GT, CompOp.GTE, CompOp.EQ])
@pytest.mark.parametrize("n", OVERSHOOTING_N)
def test_the_other_satisfying_branches_are_unaffected(op, n):
    """`>` and `>=` overshoot deliberately. `==` distributes a floor plus a remainder."""
    values = tm._sum_target_values(op, THRESHOLD, n=n, satisfying=True)
    assert _holds(op, sum(values)), (
        f"sum({values})={sum(values)!r} does not satisfy {op.value} {THRESHOLD}"
    )


def test_a_share_that_cannot_be_found_raises():
    """A NaN threshold exhausts the bounded step-down loop, which raises."""
    with pytest.raises(RuntimeError, match="sums to <="):
        tm._sum_share_at_most(float("nan"), 7)


class TestFixSumPrereqValuesRaises:
    """`_fix_sum_prereq_values` raises when its clamp leaves the guard unsatisfied."""

    def test_unsatisfiable_clamping_raises(self):
        """Three members declared [200000.0, 300000.0] cannot sum under 500000.0 at any value."""
        ir, production = _ir(minimum=200000.0, maximum=300000.0)
        cond = _sum_guard(CompOp.LTE)
        # Three members at their declared minimum already total 600000.
        prereqs_raw = [
            (f"/cast", {"id": f"_prereq_{i}", "salary": 250000.0}, "cast_members", f"_prereq_{i}")
            for i in range(3)
        ]
        with pytest.raises(RuntimeError, match="Sum prereq fix left condition unsatisfied"):
            tm._fix_sum_prereq_values(prereqs_raw, (cond,), ir)

    def test_the_error_names_the_field_and_its_bounds(self):
        """The field and its bounds tell an impossible schema apart from a seeder defect."""
        ir, production = _ir(minimum=200000.0, maximum=300000.0)
        prereqs_raw = [
            ("/cast", {"id": f"_prereq_{i}", "salary": 250000.0}, "cast_members", f"_prereq_{i}")
            for i in range(3)
        ]
        with pytest.raises(RuntimeError) as excinfo:
            tm._fix_sum_prereq_values(prereqs_raw, (_sum_guard(CompOp.LTE),), ir)
        message = str(excinfo.value)
        assert "salary" in message
        assert "200000.0" in message and "300000.0" in message

    def test_a_satisfiable_redistribution_still_returns_quietly(self):
        """The raise must be reachable only when the guard actually ends up unsatisfied."""
        ir, production = _ir()
        prereqs_raw = [
            ("/cast", {"id": f"_prereq_{i}", "salary": 900000.0}, "cast_members", f"_prereq_{i}")
            for i in range(7)
        ]
        tm._fix_sum_prereq_values(prereqs_raw, (_sum_guard(CompOp.LTE),), ir)
        total = sum(data["salary"] for _, data, _, _ in prereqs_raw)
        assert total <= THRESHOLD, f"{total!r} still over {THRESHOLD}"

    def test_an_already_holding_sum_is_left_alone(self):
        """Nothing to redistribute means nothing to verify."""
        ir, production = _ir()
        prereqs_raw = [
            ("/cast", {"id": f"_prereq_{i}", "salary": 1000.0}, "cast_members", f"_prereq_{i}")
            for i in range(7)
        ]
        tm._fix_sum_prereq_values(prereqs_raw, (_sum_guard(CompOp.LTE),), ir)
        assert [data["salary"] for _, data, _, _ in prereqs_raw] == [1000.0] * 7


def test_a_sweep_of_thresholds_and_divisors_never_overshoots():
    """A seeded sweep of float and int thresholds against n in 1..20 never overshoots."""
    rng = random.Random(19)
    overshoots = []
    for _ in range(20000):
        threshold = rng.choice([
            rng.uniform(0.01, 1e6),
            float(rng.randint(1, 10 ** 6)),
            rng.randint(1, 10 ** 6),
        ])
        n = rng.randint(1, 20)
        share = tm._sum_share_at_most(threshold, n)
        if not sum([share] * n) <= threshold:
            overshoots.append((threshold, n, share))
    assert not overshoots, f"{len(overshoots)} overshooting pairs, first: {overshoots[:3]}"
