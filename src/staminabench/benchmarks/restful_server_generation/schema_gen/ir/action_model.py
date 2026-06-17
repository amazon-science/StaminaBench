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


def conditions_satisfiable(conditions: tuple, field_types: Optional[dict] = None) -> bool:
    """Check if a set of conditions can be simultaneously satisfied.

    Detects contradictions like field < 26 AND field > 56 on the same field.
    Also detects conflicting AnyAll("all") sub-conditions on the same list field
    (e.g. all(items, item.score > 50) AND all(items, item.score < 30)).

    `field_types` optionally maps a field path ("this.n") to its IR type string.
    When a field is "int", an open interval that contains no integer is detected as
    unsatisfiable (e.g. n > 5 AND n < 6: no integer lies in (5, 6) even though the
    real interval is non-empty). Without it, integer-window emptiness can't be seen
    and the happy-path seeder would land on a value that fails its own guard.
    """
    field_types = field_types or {}
    # Collect numeric bounds per field
    field_bounds: dict[str, dict] = {}  # field_path -> {lower, upper, eq_values, neq_values}

    # Also collect AnyAll("all") sub-condition bounds by (list_field, sub_field)
    anyall_sub_bounds: dict[tuple, dict] = {}

    for cond in conditions:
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
        if not isinstance(cond.left, FieldRef) or not isinstance(cond.right, Literal):
            continue
        # Numeric and datetime literals are both totally ordered: canonical
        # datetime strings ("YYYY-MM-DD hh:mm:ss") sort lexicographically the same
        # as chronologically, so the same bounds reasoning catches e.g.
        # end_default <= '2020-09-24' AND end_default >= '2021-04-07'.
        if not isinstance(cond.right.value, (int, float, str)):
            continue

        field_key = ".".join(cond.left.path)
        val = cond.right.value

        if field_key not in field_bounds:
            # None sentinels mean "unbounded" — type-agnostic, so the same logic
            # works for numeric and datetime-string literals. A field carries only
            # one literal type across its conditions, so comparisons never mix types.
            field_bounds[field_key] = {
                "lower": None, "lower_inclusive": True,
                "upper": None, "upper_inclusive": True,
                "eq": None,
                "neq": set(),
            }
        b = field_bounds[field_key]

        match cond.op:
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
                # Two different EQ values on the same field can never both hold.
                if b["eq"] is not None and b["eq"] != val:
                    return False
                b["eq"] = val
            case CompOp.NEQ:
                b["neq"].add(val)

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

    Only int/float fields with a min/max are guarded, and ArithExpr SetFields are
    exempt (their result varies with inputs and the happy path can't be kept green).
    """
    if not (isinstance(field_def.type, str) and field_def.type in ("int", "float")):
        return False
    if field_def.minimum is None and field_def.maximum is None:
        return False
    if isinstance(effect, SetField) and isinstance(effect.value, ArithExpr):
        return False
    return True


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


def effect_bounds_check_python(
    effect: SimpleEffect, field_def, var: str = "item", indent: str = "    "
) -> str:
    """Generate a guard that raises 409 if applying `effect` to `field_def` would
    violate its numeric bounds. Returns '' when the field has no numeric bounds.

    The action must fail with NO state change when an effect would push a field
    past its minimum/maximum, so this check is emitted before any mutation.
    """
    if not _bounds_guarded(effect, field_def):
        return ""
    value_expr = effect_value_python_expr(effect, var)
    return (
        f"{indent}_new_val = {value_expr}\n"
        + _bounds_check_lines("_new_val", field_def, effect.field_name, indent)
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


def cross_entity_effect_check_python(effect: Effect, entities, idx: int, var: str = "item") -> str:
    """Phase-1 (validate, no mutation) code for a cross-entity/for-each effect.

    Loads the referenced entity/entities into an indexed variable (reused by the
    matching apply step) and raises 409 if the inner numeric effect would push a
    field out of bounds. The load is emitted unconditionally so the apply phase can
    reuse it, even when no bounds check applies.
    """
    ref_field_def = entities[effect.ref_entity].fields.get(effect.effect.field_name)
    guarded = ref_field_def is not None and _bounds_guarded(effect.effect, ref_field_def)

    if isinstance(effect, CrossEntityEffect):
        ref_var = f"_ce_ref_{idx}"
        code = f"    {ref_var} = repos['{effect.ref_entity}'].get({var}.{effect.ref_field})\n"
        if guarded:
            value_expr = effect_value_python_expr(effect.effect, var=ref_var)
            code += f"    if {ref_var} is not None:\n"
            code += f"        _new_val = {value_expr}\n"
            code += _bounds_check_lines(
                "_new_val", ref_field_def, effect.effect.field_name, indent="        "
            )
        return code
    elif isinstance(effect, ForEachEffect):
        refs_var = f"_fe_refs_{idx}"
        code = (
            f"    {refs_var} = [repos['{effect.ref_entity}'].get(_rid) "
            f"for _rid in ({var}.{effect.list_field} or [])]\n"
        )
        if guarded:
            value_expr = effect_value_python_expr(effect.effect, var="_fe_ref")
            code += f"    for _fe_ref in {refs_var}:\n"
            code += f"        if _fe_ref is not None:\n"
            code += f"            _new_val = {value_expr}\n"
            code += _bounds_check_lines(
                "_new_val", ref_field_def, effect.effect.field_name, indent="            "
            )
        return code
    raise ValueError(f"Not a cross-entity effect: {type(effect)}")


def cross_entity_effect_apply_python(effect: Effect, idx: int, var: str = "item") -> str:
    """Phase-2 (apply) code for a cross-entity/for-each effect.

    Re-fetches the referenced entity right before updating it, rather than reusing
    the phase-1 snapshot. When an action has several effects on the SAME referenced
    entity (e.g. increment Customer.total_reservations AND set Customer.last_contact),
    each must build on the previous write — a stale snapshot's full model_copy would
    silently clobber a sibling effect's change (lost update). The repo is the single
    source of truth, so a fresh get() sees prior effects. Phase 1 already validated all
    bounds against the pre-mutation state, so atomicity (no partial write past a failed
    bounds check) is preserved.
    """
    if isinstance(effect, CrossEntityEffect):
        cur_var = f"_ce_cur_{idx}"
        inner_update = effect_to_python_update(effect.effect, var=cur_var)
        return (
            f"    {cur_var} = repos['{effect.ref_entity}'].get({var}.{effect.ref_field})\n"
            f"    if {cur_var} is not None:\n"
            f"        repos['{effect.ref_entity}'].update("
            f"{var}.{effect.ref_field}, "
            f"{cur_var}.model_copy(update={{{inner_update}}}))\n"
        )
    elif isinstance(effect, ForEachEffect):
        refs_var = f"_fe_refs_{idx}"
        inner_update = effect_to_python_update(effect.effect, var="_fe_cur")
        return (
            f"    for _fe_ref in {refs_var}:\n"
            f"        if _fe_ref is not None:\n"
            f"            _fe_cur = repos['{effect.ref_entity}'].get(_fe_ref.id)\n"
            f"            if _fe_cur is not None:\n"
            f"                repos['{effect.ref_entity}'].update("
            f"_fe_cur.id, "
            f"_fe_cur.model_copy(update={{{inner_update}}}))\n"
        )
    raise ValueError(f"Not a cross-entity effect: {type(effect)}")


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
