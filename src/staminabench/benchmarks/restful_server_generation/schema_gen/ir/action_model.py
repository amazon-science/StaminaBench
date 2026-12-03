"""Action and condition AST types for business logic."""

import re
from dataclasses import dataclass, field
from enum import Enum
from types import SimpleNamespace
from typing import Union, List, Optional


# --- Expressions ---

@dataclass(frozen=True)
class FieldRef:
    """Reference to a field on the current entity: this.total, this.status"""
    path: List[str]  # ["this", "field_name"]


@dataclass(frozen=True)
class Literal:
    """A literal value used in conditions."""
    value: Union[int, float, str, bool, None]


@dataclass(frozen=True)
class ArithExpr:
    """Arithmetic expression over entity fields, stored as evaluable Python string.

    Examples:
        "this.price * this.quantity"
        "this.balance - this.withdrawal"
        "(this.base + this.tax) * 1.08"
        "this.count + 1"
    """
    src: str

    def field_refs(self) -> List[str]:
        """Extract field names referenced via this.<field>."""
        return re.findall(r'this\.(\w+)', self.src)

    def eval(self, entity_data: dict):
        """Evaluate expression against entity data."""
        ns = SimpleNamespace(**entity_data)
        return eval(self.src, {"__builtins__": {}}, {"this": ns})

    def to_python(self, var: str = "item") -> str:
        """Convert to Python code by replacing this. with var."""
        return re.sub(r'this\.', f'{var}.', self.src)


# Allowed tokens in ArithExpr: this.<field>, numbers, + - * (), whitespace.
# Division is deliberately excluded: a divisor field can be 0, and the result is not
# bounds-guarded, so `/` risks a runtime ZeroDivisionError in the ground-truth server
# (500) and in test-assertion evaluation (eval). No sampler emits division.
_ARITH_EXPR_PATTERN = re.compile(
    r'^[\s\d\.\+\-\*\(\)]+$|this\.\w+'
)

def validate_arith_expr(src: str) -> bool:
    """Check that an expression only contains safe tokens (no division)."""
    # Remove all this.<field> references, then check remainder is only safe math
    stripped = re.sub(r'this\.\w+', '0', src)
    return bool(re.match(r'^[\s\d\.\+\-\*\(\)]+$', stripped))


@dataclass(frozen=True)
class Aggregate:
    """Aggregate over a list reference field.

    Examples:
        count(this.items) — number of IDs in the list
        sum(this.items, price) — sum of 'price' across referenced entities
    """
    func: str        # "count" or "sum"
    list_field: str  # field name on this entity (a ListType(of=RefType))
    ref_entity: str  # the entity type referenced by the list
    value_field: str = ""  # for sum: field to sum on referenced entity; empty for count


Expr = Union[FieldRef, Literal, ArithExpr, Aggregate]


# --- Conditions ---

class CompOp(Enum):
    EQ = "=="
    NEQ = "!="
    GT = ">"
    GTE = ">="
    LT = "<"
    LTE = "<="


@dataclass(frozen=True)
class Comparison:
    left: Expr
    op: CompOp
    right: Expr


@dataclass(frozen=True)
class IsNull:
    expr: Expr


@dataclass(frozen=True)
class IsNotNull:
    expr: Expr


@dataclass(frozen=True)
class And:
    conditions: tuple  # tuple of Condition


@dataclass(frozen=True)
class AnyAll:
    """Check if any/all items in a list reference satisfy a sub-condition.

    Examples:
        any(this.items, item.active == true)
        all(this.orders, item.total > 0)
    """
    quantifier: str          # "any" or "all"
    list_field: str          # field name on this entity (ListType(of=RefType))
    ref_entity: str          # the entity type referenced
    sub_condition: "Condition"  # condition on the referenced entity's fields


Condition = Union[Comparison, IsNull, IsNotNull, And, AnyAll]


def _aggregate_key(agg: "Aggregate") -> str:
    """Return the bounds-tracking key for an aggregate, distinct from any scalar field path."""
    return f"{agg.func}(this.{agg.list_field}.{agg.value_field})"


def _apply_comparison_bound(b: dict, op: "CompOp", val) -> bool:
    """Fold one comparison against a literal into a field's accumulated bounds.

    `b` is a bounds dict from `conditions_satisfiable._ensure`. The result is False when
    the comparison conflicts with an earlier EQ value.
    """
    match op:
        case CompOp.GT:
            if b["lower"] is None or val > b["lower"] or (val == b["lower"] and b["lower_inclusive"]):
                b["lower"] = val
                b["lower_inclusive"] = False
        case CompOp.GTE:
            if b["lower"] is None or val > b["lower"]:
                b["lower"] = val
                b["lower_inclusive"] = True
        case CompOp.LT:
            if b["upper"] is None or val < b["upper"] or (val == b["upper"] and b["upper_inclusive"]):
                b["upper"] = val
                b["upper_inclusive"] = False
        case CompOp.LTE:
            if b["upper"] is None or val < b["upper"]:
                b["upper"] = val
                b["upper_inclusive"] = True
        case CompOp.EQ:
            if b["eq"] is not None and b["eq"] != val:
                return False
            b["eq"] = val
        case CompOp.NEQ:
            b["neq"].add(val)
    return True


def conditions_satisfiable(
    conditions: tuple,
    field_types: Optional[dict] = None,
    field_constraints: Optional[dict] = None,
    anyall_field_constraints: Optional[dict] = None,
) -> bool:
    """Check if a set of conditions can be simultaneously satisfied.

    Detects contradictions like field < 26 AND field > 56 on the same field.
    Also detects conflicting AnyAll("all") sub-conditions on the same list field
    (e.g. all(items, item.score > 50) AND all(items, item.score < 30)).

    `field_types` optionally maps a field path ("this.n") to its IR type string.
    When a field is "int", an open interval that contains no integer is detected as
    unsatisfiable (e.g. n > 5 AND n < 6: no integer lies in (5, 6) even though the
    real interval is non-empty). Without it, integer-window emptiness can't be seen
    and the happy-path seeder would land on a value that fails its own guard.

    `field_constraints` optionally maps a field path ("this.n") to its declared
    (minimum, maximum). Either bound may be None.
    """
    # The copy keeps the caller's dict free of the count-aggregate keys added below.
    field_types = dict(field_types or {})
    field_constraints = field_constraints or {}
    anyall_field_constraints = anyall_field_constraints or {}
    # Collect numeric bounds per field
    field_bounds: dict[str, dict] = {}  # field_path -> {lower, upper, eq_values, neq_values}

    def _ensure(field_key):
        if field_key not in field_bounds:
            field_bounds[field_key] = {
                "lower": None, "lower_inclusive": True,
                "upper": None, "upper_inclusive": True,
                "eq": None, "neq": set(),
            }
        return field_bounds[field_key]

    for field_key, (fmin, fmax) in field_constraints.items():
        if fmin is None and fmax is None:
            continue
        b = _ensure(field_key)
        if fmin is not None:
            b["lower"] = fmin
            b["lower_inclusive"] = True
        if fmax is not None:
            b["upper"] = fmax
            b["upper_inclusive"] = True

    # Also collect AnyAll("all") sub-condition bounds by (list_field, sub_field)
    anyall_sub_bounds: dict[tuple, dict] = {}

    for key, (fmin, fmax) in anyall_field_constraints.items():
        if fmin is None and fmax is None:
            continue
        anyall_sub_bounds[key] = {
            "lower": fmin if fmin is not None else float("-inf"), "lower_inclusive": True,
            "upper": fmax if fmax is not None else float("inf"), "upper_inclusive": True,
        }

    # And conditions are flattened so a Comparison nested inside an And is still checked.
    def _flatten(conds):
        flat = []
        for c in conds:
            if isinstance(c, And):
                flat.extend(_flatten(c.conditions))
            else:
                flat.append(c)
        return flat

    for cond in _flatten(conditions):
        # Check AnyAll("all") sub-conditions for conflicting bounds
        if isinstance(cond, AnyAll) and cond.quantifier == "all":
            sub = cond.sub_condition
            if (isinstance(sub, Comparison)
                    and isinstance(sub.left, FieldRef)
                    and isinstance(sub.right, Literal)
                    and isinstance(sub.right.value, (int, float))):
                key = (cond.list_field, ".".join(sub.left.path))
                val = sub.right.value
                if key not in anyall_sub_bounds:
                    anyall_sub_bounds[key] = {
                        "lower": float("-inf"), "lower_inclusive": True,
                        "upper": float("inf"), "upper_inclusive": True,
                    }
                b = anyall_sub_bounds[key]
                match sub.op:
                    case CompOp.GT:
                        if val > b["lower"] or (val == b["lower"] and b["lower_inclusive"]):
                            b["lower"] = val
                            b["lower_inclusive"] = False
                    case CompOp.GTE:
                        if val > b["lower"]:
                            b["lower"] = val
                            b["lower_inclusive"] = True
                    case CompOp.LT:
                        if val < b["upper"] or (val == b["upper"] and b["upper_inclusive"]):
                            b["upper"] = val
                            b["upper_inclusive"] = False
                    case CompOp.LTE:
                        if val < b["upper"]:
                            b["upper"] = val
                            b["upper_inclusive"] = True
            continue

        if not isinstance(cond, Comparison):
            continue
        if not isinstance(cond.right, Literal):
            continue
        if isinstance(cond.left, Aggregate):
            # Two guards on one aggregate can contradict each other like two guards on one
            # field, e.g. count(x) < 1 AND count(x) >= 2.
            if not isinstance(cond.right.value, (int, float)):
                continue
            agg_key = _aggregate_key(cond.left)
            b = _ensure(agg_key)
            if cond.left.func == "count":
                # A list length is a non-negative integer.
                field_types[agg_key] = "int"
                if b["lower"] is None:
                    b["lower"] = 0
                    b["lower_inclusive"] = True
            if not _apply_comparison_bound(b, cond.op, cond.right.value):
                return False
            continue
        if not isinstance(cond.left, FieldRef):
            continue
        # Numeric and datetime literals are both totally ordered: canonical
        # datetime strings ("YYYY-MM-DD hh:mm:ss") sort lexicographically the same
        # as chronologically, so the same bounds reasoning catches e.g.
        # end_default <= '2020-09-24' AND end_default >= '2021-04-07'.
        if not isinstance(cond.right.value, (int, float, str)):
            continue

        field_key = ".".join(cond.left.path)
        val = cond.right.value

        # None sentinels mean "unbounded" for numeric and datetime-string literals alike.
        # A field never mixes literal types across its conditions.
        b = _ensure(field_key)

        if not _apply_comparison_bound(b, cond.op, val):
            return False

    # Check each field's bounds for contradictions. lo/hi are None when that side
    # is unbounded, so guard every comparison against None.
    for field_key, b in field_bounds.items():
        lo, hi = b["lower"], b["upper"]
        both_bounded = lo is not None and hi is not None
        if both_bounded and lo > hi:
            return False
        if both_bounded and lo == hi and not (b["lower_inclusive"] and b["upper_inclusive"]):
            return False
        # Integer fields: an open/half-open interval can be real-non-empty yet contain
        # no integer (e.g. n > 5 AND n < 6, or n > 5 AND n <= 5.5). Compute the smallest
        # and largest admissible integers and reject if none fits.
        if (both_bounded and field_types.get(field_key) == "int"
                and isinstance(lo, (int, float)) and isinstance(hi, (int, float))):
            import math
            min_int = math.ceil(lo) if b["lower_inclusive"] else math.floor(lo) + 1
            max_int = math.floor(hi) if b["upper_inclusive"] else math.ceil(hi) - 1
            if min_int > max_int:
                return False
        if b["eq"] is not None:
            eq = b["eq"]
            if lo is not None and eq < lo:
                return False
            if hi is not None and eq > hi:
                return False
            if lo is not None and eq == lo and not b["lower_inclusive"]:
                return False
            if hi is not None and eq == hi and not b["upper_inclusive"]:
                return False
            # x == eq contradicts x != eq.
            if eq in b["neq"]:
                return False
        # An exactly-pinned range [lo, lo] excluded by a != lo is unsatisfiable.
        if both_bounded and lo == hi and b["lower_inclusive"] and b["upper_inclusive"] and lo in b["neq"]:
            return False

    # Check AnyAll sub-condition bounds for contradictions
    for key, b in anyall_sub_bounds.items():
        lo, hi = b["lower"], b["upper"]
        if lo > hi:
            return False
        if lo == hi and not (b["lower_inclusive"] and b["upper_inclusive"]):
            return False

    return True


# --- Effects ---

@dataclass(frozen=True)
class SetField:
    """Set a field to a literal value when action fires."""
    field_name: str
    value: Expr  # Literal value to set


@dataclass(frozen=True)
class IncrementField:
    """Increment a numeric field by an amount when action fires."""
    field_name: str
    amount: Union[int, float]


SimpleEffect = Union[SetField, IncrementField]


def clamp_increment_amount(amount, field_def):
    """Clamp an increment amount so a happy path exists for a bounded numeric field.

    The action fails (409) at runtime if an increment would push the field past a
    bound. If the amount exceeds the headroom that the seeded starting value can
    provide, NO starting value leaves room, so the happy-path test could never pass.
    Clamping the amount keeps the effect meaningful and the happy path satisfiable.

    This MUST stay consistent with `_give_increment_headroom` (ir/test_model.py), which
    seeds the happy-path starting value using an effective range of
    `[min or 0, max or (lo + 1000)]`. We clamp the amount to that same span so the
    seeded value always leaves room. Unbounded fields (no min AND no max) are not
    guarded at runtime, so the amount is returned unchanged. Returns the clamped
    amount, cast to int for int fields.
    """
    if field_def.minimum is None and field_def.maximum is None:
        return amount
    lo = field_def.minimum if field_def.minimum is not None else 0
    hi = field_def.maximum if field_def.maximum is not None else lo + 1000
    span = hi - lo
    if amount > span:
        amount = span
    elif amount < -span:
        amount = -span
    return int(amount) if field_def.type == "int" else amount


@dataclass(frozen=True)
class CrossEntityEffect:
    """Apply an effect to a single referenced entity (via RefType field).

    Example: when Order is cancelled, set payment.status to "refunded"
    """
    ref_field: str           # field on this entity (RefType) e.g. "payment"
    ref_entity: str          # the entity type referenced e.g. "Payment"
    effect: SimpleEffect     # SetField or IncrementField on the referenced entity


@dataclass(frozen=True)
class ForEachEffect:
    """Apply an effect to all entities in a list reference (via ListType field).

    Example: when Order is cancelled, set each item's status to "cancelled"
    """
    list_field: str          # field on this entity (ListType) e.g. "items"
    ref_entity: str          # the entity type referenced e.g. "OrderItem"
    effect: SimpleEffect     # SetField or IncrementField on each referenced entity


Effect = Union[SetField, IncrementField, CrossEntityEffect, ForEachEffect]


# --- Actions ---

@dataclass(frozen=True)
class ActionDef:
    """An action that transitions an enum field on an entity.

    Actions map to POST /entity/{id}/action_name endpoints.
    """
    entity: str              # which entity this action belongs to
    name: str                # e.g., "submit", "cancel"
    status_field: str        # which enum field to transition (e.g., "status")
    from_values: tuple       # valid current values of that field (tuple for frozen)
    target_value: str        # new value after action succeeds
    conditions: tuple = ()   # tuple of Condition — additional guards
    effects: tuple = ()      # tuple of Effect — side effects beyond enum transition


def effect_to_python_update(effect: Effect, var: str = "item") -> str:
    """Convert a simple Effect to a Python dict entry for model_copy(update={...}).

    Returns a string like: '"field_name": value_expr'
    Only works for SetField and IncrementField (same-entity effects).
    """
    if isinstance(effect, SetField):
        if isinstance(effect.value, ArithExpr):
            return f'"{effect.field_name}": {effect.value.to_python(var)}'
        value = _expr_to_python(effect.value, var)
        return f'"{effect.field_name}": {value}'
    elif isinstance(effect, IncrementField):
        return f'"{effect.field_name}": {var}.{effect.field_name} + {effect.amount!r}'
    raise ValueError(f"Unknown effect type for update dict: {type(effect)}")


def effect_value_python_expr(effect: SimpleEffect, var: str = "item") -> str:
    """Return the Python expression for the new value a SimpleEffect would produce.

    Used both to build the model_copy update dict and to pre-check the value
    against field constraints before applying. Only SetField/IncrementField.
    """
    if isinstance(effect, SetField):
        if isinstance(effect.value, ArithExpr):
            return effect.value.to_python(var)
        return _expr_to_python(effect.value, var)
    elif isinstance(effect, IncrementField):
        return f"{var}.{effect.field_name} + {effect.amount!r}"
    raise ValueError(f"Cannot compute value expr for effect type: {type(effect)}")


def compose_same_field_value_expr(effects: list, field_name: str, var: str = "item") -> str:
    """Compose a single value expression for several effects targeting one field.

    Applies the effects in order so nothing is lost when an action has more than one
    same-entity effect on the same field (e.g. two increments accumulate; a later
    SetField resets). Without this, separate model_copy dict entries collide on the
    key and only the last survives, and each effect's increment reads the pre-action
    value rather than the chained one.
    """
    expr = f"{var}.{field_name}"
    for effect in effects:
        if isinstance(effect, SetField):
            if isinstance(effect.value, ArithExpr):
                expr = effect.value.to_python(var)
            else:
                expr = _expr_to_python(effect.value, var)
        elif isinstance(effect, IncrementField):
            expr = f"({expr}) + {effect.amount!r}"
        else:
            raise ValueError(f"Cannot compose effect type: {type(effect)}")
    return expr


def _bounds_guarded(effect: SimpleEffect, field_def) -> bool:
    """Whether a numeric bounds guard applies to `effect` on `field_def`.

    Only int/float fields with a min/max are guarded. The effect type does not matter.
    """
    if not (isinstance(field_def.type, str) and field_def.type in ("int", "float")):
        return False
    if field_def.minimum is None and field_def.maximum is None:
        return False
    return True


def _int_coerce_arith(value_expr: str, field_def, has_arith: bool) -> str:
    """Wrap a value expression in int() when storing an ArithExpr result into an int field.

    The test side applies the same truncation.
    """
    if (
        has_arith
        and field_def is not None
        and isinstance(field_def.type, str)
        and field_def.type == "int"
    ):
        return f"int({value_expr})"
    return value_expr


def _bounds_check_lines(value_var: str, field_def, field_name: str, indent: str) -> str:
    """Emit `if <value_var> out of bounds: raise 409` lines for a numeric field."""
    checks = []
    if field_def.minimum is not None:
        checks.append(f"{value_var} < {field_def.minimum!r}")
    if field_def.maximum is not None:
        checks.append(f"{value_var} > {field_def.maximum!r}")
    cond = " or ".join(checks)
    return (
        f"{indent}if {cond}:\n"
        f"{indent}    raise HTTPException(status_code=409, "
        f'detail="Effect on {field_name} would violate field constraints")\n'
    )


def field_value_bounds_check_python(value_var: str, field_def, field_name: str, indent: str = "    ") -> str:
    """Emit a 409 bounds guard for an already-computed value bound to `value_var`.

    Returns '' when the field is non-numeric or has no min/max. Used when several
    same-field effects are composed into one value (see compose_same_field_value_expr)
    and the final value must be checked once.
    """
    if not (isinstance(field_def.type, str) and field_def.type in ("int", "float")):
        return ""
    if field_def.minimum is None and field_def.maximum is None:
        return ""
    return _bounds_check_lines(value_var, field_def, field_name, indent)


def group_cross_entity_effects(effects: tuple) -> dict:
    """Group an action's cross-entity/for-each effects by the runtime target they write.

    The result is an insertion-ordered dict of key -> outer effects in effect order.
    Same-entity effects are skipped.
    """
    groups: dict = {}
    for effect in effects:
        if isinstance(effect, CrossEntityEffect):
            key = ("ce", effect.ref_field, effect.ref_entity, effect.effect.field_name)
        elif isinstance(effect, ForEachEffect):
            key = ("fe", effect.list_field, effect.ref_entity, effect.effect.field_name)
        else:
            continue
        groups.setdefault(key, []).append(effect)
    return groups


def composed_effects_feasible(inner_effects: list, field_def) -> bool:
    """Return whether some starting value lets a chain of same-field effects stay in bounds.

    A chain with a non-literal `set` is accepted and left to the runtime bounds check.
    """
    if not (isinstance(field_def.type, str) and field_def.type in ("int", "float")):
        return True
    if field_def.minimum is None and field_def.maximum is None:
        return True

    constant = None  # the result so far, once a literal set has pinned it
    net = 0
    for effect in inner_effects:
        if isinstance(effect, SetField):
            if isinstance(effect.value, Literal) and isinstance(effect.value.value, (int, float)):
                constant = effect.value.value
                net = 0
            else:
                return True
        elif isinstance(effect, IncrementField):
            if constant is not None:
                constant += effect.amount
            else:
                net += effect.amount

    if constant is not None:
        if field_def.minimum is not None and constant < field_def.minimum:
            return False
        if field_def.maximum is not None and constant > field_def.maximum:
            return False
        return True
    return clamp_increment_amount(net, field_def) == net


def action_effects_feasible(action, entities) -> bool:
    """Return whether every field an action writes can end up in bounds on the happy path."""
    same_entity: dict = {}
    for effect in action.effects:
        if isinstance(effect, (SetField, IncrementField)):
            same_entity.setdefault(effect.field_name, []).append(effect)

    acting_entity = entities.get(action.entity)
    if acting_entity is not None:
        for field_name, effects in same_entity.items():
            field_def = acting_entity.fields.get(field_name)
            if field_def is not None and not composed_effects_feasible(effects, field_def):
                return False

    for group_effects in group_cross_entity_effects(action.effects).values():
        representative = group_effects[0]
        ref_entity = entities.get(representative.ref_entity)
        if ref_entity is None:
            continue
        field_def = ref_entity.fields.get(representative.effect.field_name)
        if field_def is None:
            continue
        if not composed_effects_feasible([e.effect for e in group_effects], field_def):
            return False
    return True


def cross_entity_effect_check_python(
    group_effects: list, entities, idx: int, var: str = "item"
) -> str:
    """Return the phase-1 code that validates one group of cross-entity/for-each effects.

    The apply step reuses the variable this code loads. The load is therefore emitted
    even when no bounds check applies.
    """
    representative = group_effects[0]
    inner_effects = [e.effect for e in group_effects]
    field_name = representative.effect.field_name
    ref_field_def = entities[representative.ref_entity].fields.get(field_name)
    guarded = ref_field_def is not None and _bounds_guarded(representative.effect, ref_field_def)

    if isinstance(representative, CrossEntityEffect):
        ref_var = f"_ce_ref_{idx}"
        code = (
            f"    {ref_var} = repos['{representative.ref_entity}']"
            f".get({var}.{representative.ref_field})\n"
        )
        if guarded:
            value_expr = compose_same_field_value_expr(inner_effects, field_name, var=ref_var)
            code += f"    if {ref_var} is not None:\n"
            code += f"        _new_val = {value_expr}\n"
            code += _bounds_check_lines(
                "_new_val", ref_field_def, field_name, indent="        "
            )
        return code
    elif isinstance(representative, ForEachEffect):
        refs_var = f"_fe_refs_{idx}"
        code = (
            f"    {refs_var} = [repos['{representative.ref_entity}'].get(_rid) "
            f"for _rid in ({var}.{representative.list_field} or [])]\n"
        )
        if guarded:
            value_expr = compose_same_field_value_expr(
                inner_effects, field_name, var="_fe_ref"
            )
            code += f"    for _fe_ref in {refs_var}:\n"
            code += f"        if _fe_ref is not None:\n"
            code += f"            _new_val = {value_expr}\n"
            code += _bounds_check_lines(
                "_new_val", ref_field_def, field_name, indent="            "
            )
        return code
    raise ValueError(f"Not a cross-entity effect: {type(representative)}")


def cross_entity_effect_apply_python(group_effects: list, idx: int, var: str = "item") -> str:
    """Return the phase-2 code that applies one group of cross-entity/for-each effects.

    The code re-fetches the referenced entity before each update. A stale phase-1
    snapshot would clobber an earlier group's write to the same entity.
    """
    representative = group_effects[0]
    inner_effects = [e.effect for e in group_effects]
    field_name = representative.effect.field_name

    if isinstance(representative, CrossEntityEffect):
        cur_var = f"_ce_cur_{idx}"
        value_expr = compose_same_field_value_expr(inner_effects, field_name, var=cur_var)
        return (
            f"    {cur_var} = repos['{representative.ref_entity}']"
            f".get({var}.{representative.ref_field})\n"
            f"    if {cur_var} is not None:\n"
            f"        repos['{representative.ref_entity}'].update("
            f"{var}.{representative.ref_field}, "
            f'{cur_var}.model_copy(update={{"{field_name}": {value_expr}}}))\n'
        )
    elif isinstance(representative, ForEachEffect):
        refs_var = f"_fe_refs_{idx}"
        value_expr = compose_same_field_value_expr(inner_effects, field_name, var="_fe_cur")
        return (
            f"    for _fe_ref in {refs_var}:\n"
            f"        if _fe_ref is not None:\n"
            f"            _fe_cur = repos['{representative.ref_entity}'].get(_fe_ref.id)\n"
            f"            if _fe_cur is not None:\n"
            f"                repos['{representative.ref_entity}'].update("
            f"_fe_cur.id, "
            f'_fe_cur.model_copy(update={{"{field_name}": {value_expr}}}))\n'
        )
    raise ValueError(f"Not a cross-entity effect: {type(representative)}")


def effect_to_nl(effect: Effect) -> str:
    """Convert an Effect to natural language."""
    if isinstance(effect, SetField):
        if isinstance(effect.value, ArithExpr):
            return f"sets {effect.field_name} to {effect.value.src}"
        value_str = _expr_to_concise(effect.value)
        return f"sets {effect.field_name} to {value_str}"
    elif isinstance(effect, IncrementField):
        if effect.amount >= 0:
            return f"increments {effect.field_name} by {effect.amount}"
        else:
            return f"decrements {effect.field_name} by {abs(effect.amount)}"
    elif isinstance(effect, CrossEntityEffect):
        inner_nl = effect_to_nl(effect.effect)
        return f"on the referenced {effect.ref_entity} (via {effect.ref_field}), {inner_nl}"
    elif isinstance(effect, ForEachEffect):
        inner_nl = effect_to_nl(effect.effect)
        return f"for each {effect.ref_entity} in {effect.list_field}, {inner_nl}"
    raise ValueError(f"Unknown effect type: {type(effect)}")


def condition_to_python_expr(condition: Condition, var: str = "item") -> str:
    """Convert a Condition AST to a Python expression string for code generation.

    Args:
        condition: The condition to convert
        var: The variable name to access fields on (e.g., "item")
    """
    if isinstance(condition, Comparison):
        left = _expr_to_python(condition.left, var)
        right = _expr_to_python(condition.right, var)
        return f"({left} {condition.op.value} {right})"
    elif isinstance(condition, IsNull):
        expr = _expr_to_python(condition.expr, var)
        return f"({expr} is None)"
    elif isinstance(condition, IsNotNull):
        expr = _expr_to_python(condition.expr, var)
        return f"({expr} is not None)"
    elif isinstance(condition, And):
        parts = [condition_to_python_expr(c, var) for c in condition.conditions]
        return " and ".join(parts)
    elif isinstance(condition, AnyAll):
        # Generate: any/all(sub_expr for ref_id in (item.list_field or [])
        #           for _ref := repos['Entity'].get(ref_id) if _ref is not None)
        ref_var = "_ref"
        sub_expr = condition_to_python_expr(condition.sub_condition, var=ref_var)
        return (
            f"{condition.quantifier}("
            f"{sub_expr} "
            f"for _rid in ({var}.{condition.list_field} or []) "
            f"for {ref_var} in [repos['{condition.ref_entity}'].get(_rid)] "
            f"if {ref_var} is not None"
            f")"
        )
    raise ValueError(f"Unknown condition type: {type(condition)}")


def condition_to_nl(condition: Condition, entity_name: str) -> str:
    """Convert a Condition AST to a concise description."""
    if isinstance(condition, Comparison):
        left = _expr_to_concise(condition.left)
        right = _expr_to_concise(condition.right)
        return f"{left} {condition.op.value} {right}"
    elif isinstance(condition, IsNull):
        expr = _expr_to_concise(condition.expr)
        return f"{expr} is null"
    elif isinstance(condition, IsNotNull):
        expr = _expr_to_concise(condition.expr)
        return f"{expr} is not null"
    elif isinstance(condition, And):
        parts = [condition_to_nl(c, entity_name) for c in condition.conditions]
        return " AND ".join(parts)
    elif isinstance(condition, AnyAll):
        sub_nl = condition_to_nl(condition.sub_condition, condition.ref_entity)
        return f"{condition.quantifier} item in {condition.list_field} satisfies: {sub_nl}"
    raise ValueError(f"Unknown condition type: {type(condition)}")


def _expr_to_python(expr: Expr, var: str) -> str:
    if isinstance(expr, FieldRef):
        # ["this", "field"] -> "item.field"
        field_path = ".".join(expr.path[1:])  # skip "this"
        return f"{var}.{field_path}"
    elif isinstance(expr, Literal):
        return repr(expr.value)
    elif isinstance(expr, ArithExpr):
        return expr.to_python(var)
    elif isinstance(expr, Aggregate):
        if expr.func == "count":
            return f"len({var}.{expr.list_field} or [])"
        elif expr.func == "sum":
            # Single lookup per id (mirrors the any/all comprehension): bind the fetched
            # entity once instead of calling repos[...].get(_rid) twice.
            return (
                f"sum("
                f"(_agg_ref.{expr.value_field} or 0) "
                f"for _rid in ({var}.{expr.list_field} or []) "
                f"for _agg_ref in [repos['{expr.ref_entity}'].get(_rid)] "
                f"if _agg_ref is not None"
                f")"
            )
        raise ValueError(f"Unknown aggregate func: {expr.func}")
    raise ValueError(f"Unknown expr type: {type(expr)}")


def _expr_to_concise(expr: Expr) -> str:
    if isinstance(expr, FieldRef):
        return ".".join(expr.path)  # e.g. "this.height_alt"
    elif isinstance(expr, Literal):
        return repr(expr.value) if isinstance(expr.value, str) else str(expr.value)
    elif isinstance(expr, ArithExpr):
        return expr.src
    elif isinstance(expr, Aggregate):
        if expr.func == "count":
            return f"count({expr.list_field})"
        return f"{expr.func}({expr.list_field}.{expr.value_field})"
    raise ValueError(f"Unknown expr type: {type(expr)}")


def _expr_to_nl(expr: Expr, entity_lower: str) -> str:
    if isinstance(expr, FieldRef):
        field_name = expr.path[-1].replace("_", " ")
        return f"the {entity_lower}'s {field_name}"
    elif isinstance(expr, Literal):
        if isinstance(expr.value, str):
            return f'"{expr.value}"'
        if expr.value is None:
            return "nothing"
        return str(expr.value)
    raise ValueError(f"Unknown expr type: {type(expr)}")
