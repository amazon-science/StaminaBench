"""The happy-path seeder satisfies two comparison guards on one field in either order.

For a strict GT or LT guard, the seeder keeps a current value that already satisfies it. A
strict guard must not push the value past a sibling upper or lower bound.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent.parent))

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import FieldDef, EntityDef, IR
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
    Comparison, FieldRef, Literal, CompOp,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.test_model import _satisfy_condition


def _mk(field_def):
    e = EntityDef(name="E", fields={"g": field_def})
    ir = IR(schema_version="1", name="t", enums={}, entities={"E": e}, analytics=[])
    return e, ir


def _c(op, v):
    return Comparison(left=FieldRef(path=["this", "g"]), op=op, right=Literal(value=v))


def _seed(field_def, conds, start):
    e, ir = _mk(field_def)
    data = {"g": start}
    for op, v in conds:
        _satisfy_condition(data, _c(op, v), e, ir)
    return data["g"]


FLOAT = FieldDef(name="g", type="float", required=True, nullable=False)
INT = FieldDef(name="g", type="int", required=True, nullable=False)


def test_gt_does_not_clobber_sibling_upper_bound_both_orders():
    for conds in ([(CompOp.LTE, 1.12), (CompOp.GT, 1.0)],
                  [(CompOp.GT, 1.0), (CompOp.LTE, 1.12)]):
        g = _seed(FLOAT, conds, start=2.0)
        assert 1.0 < g <= 1.12, f"{conds} -> {g} violates (1.0, 1.12]"


def test_lt_does_not_clobber_sibling_lower_bound_both_orders():
    for conds in ([(CompOp.GTE, 5.0), (CompOp.LT, 5.5)],
                  [(CompOp.LT, 5.5), (CompOp.GTE, 5.0)]):
        g = _seed(FLOAT, conds, start=0.0)
        assert 5.0 <= g < 5.5, f"{conds} -> {g} violates [5.0, 5.5)"


def test_int_gt_does_not_clobber_sibling_upper_bound():
    g = _seed(INT, [(CompOp.LTE, 10), (CompOp.GT, 5)], start=100)
    assert 5 < g <= 10 and isinstance(g, int), f"got {g!r}"


def test_single_gt_still_steps_minimally():
    assert _seed(FLOAT, [(CompOp.GT, 1.0)], start=0.0) > 1.0
    assert _seed(FLOAT, [(CompOp.LT, 1.0)], start=5.0) < 1.0
