#!/usr/bin/env python3
"""Test action-related change specs: apply, conflicts, NL descriptions, and generator integration."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from dataclasses import replace
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import (
    IR, EntityDef, FieldDef, EnumType,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
    ActionDef, Comparison, FieldRef, Literal, CompOp,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import (
    AddEnumField, AddEnumValue, AddAction, RemoveAction,
    AddConditionToAction, RemoveConditionFromAction,
    DeleteEntity, DeleteField,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.changes.dependency import DepBuilder


def build_base_ir() -> IR:
    """Build a base IR with one entity, one enum, and one action."""
    enums = {
        "OrderStatus": EnumType(name="OrderStatus", values=["draft", "submitted", "cancelled"]),
    }
    entities = {
        "Order": EntityDef(name="Order", fields={
            "id": FieldDef(name="id", type="string", primary=True),
            "title": FieldDef(name="title", type="string", required=True),
            "total": FieldDef(name="total", type="float", required=True, minimum=0.0),
            "status": FieldDef(name="status", type="OrderStatus", default="draft"),
        }),
    }
    actions = {
        "Order.submit": ActionDef(
            entity="Order", name="submit", status_field="status",
            from_values=("draft",), target_value="submitted",
            conditions=(
                Comparison(left=FieldRef(path=["this", "total"]), op=CompOp.GT, right=Literal(value=0)),
            ),
        ),
    }
    return IR(schema_version="1.0", name="test", enums=enums, entities=entities, analytics=[], actions=actions)


def get_dep_graph(ir):
    return DepBuilder().build(ir)


# --- AddEnumField ---

def test_add_enum_field_apply():
    ir = build_base_ir()
    change = AddEnumField(entity_name="Order", field_name="priority", enum_name="Priority", default_value="low")
    result = change.apply(ir, get_dep_graph(ir))

    assert "priority" in result.new_ir.entities["Order"].fields
    assert result.new_ir.entities["Order"].fields["priority"].type == "Priority"
    assert result.new_ir.entities["Order"].fields["priority"].default == "low"
    assert "Priority" in result.new_ir.enums
    assert "low" in result.new_ir.enums["Priority"].values
    print("PASS: AddEnumField apply")


def test_add_enum_field_existing_enum():
    ir = build_base_ir()
    change = AddEnumField(entity_name="Order", field_name="phase", enum_name="OrderStatus", default_value="draft")
    result = change.apply(ir, get_dep_graph(ir))

    # Should reuse existing enum, not create a new one
    assert result.new_ir.enums["OrderStatus"].values == ["draft", "submitted", "cancelled"]
    assert result.new_ir.entities["Order"].fields["phase"].type == "OrderStatus"
    print("PASS: AddEnumField with existing enum")


def test_add_enum_field_conflicts():
    change = AddEnumField(entity_name="Order", field_name="priority", enum_name="Priority", default_value="low")
    assert change.conflicts(DeleteEntity(entity_name="Order"))
    assert change.conflicts(AddEnumField(entity_name="Order", field_name="priority", enum_name="Other", default_value="x"))
    assert not change.conflicts(AddEnumField(entity_name="Order", field_name="level", enum_name="Level", default_value="a"))
    assert not change.conflicts(DeleteEntity(entity_name="User"))
    print("PASS: AddEnumField conflicts")


def test_add_enum_field_nl():
    change = AddEnumField(entity_name="Order", field_name="priority", enum_name="Priority", default_value="low")
    desc = change.natural_language_desc()
    assert "priority" in desc
    assert "Priority" in desc
    assert "low" in desc
    print(f"PASS: AddEnumField NL: {desc}")


# --- AddEnumValue ---

def test_add_enum_value_apply():
    ir = build_base_ir()
    change = AddEnumValue(enum_name="OrderStatus", new_value="processing")
    result = change.apply(ir, get_dep_graph(ir))

    assert "processing" in result.new_ir.enums["OrderStatus"].values
    assert len(result.new_ir.enums["OrderStatus"].values) == 4
    print("PASS: AddEnumValue apply")


def test_add_enum_value_conflicts():
    c1 = AddEnumValue(enum_name="OrderStatus", new_value="processing")
    c2 = AddEnumValue(enum_name="OrderStatus", new_value="processing")
    c3 = AddEnumValue(enum_name="OrderStatus", new_value="archived")
    assert c1.conflicts(c2)
    assert not c1.conflicts(c3)
    print("PASS: AddEnumValue conflicts")


def test_add_enum_value_nl():
    change = AddEnumValue(enum_name="OrderStatus", new_value="processing")
    desc = change.natural_language_desc()
    assert "processing" in desc
    assert "OrderStatus" in desc
    print(f"PASS: AddEnumValue NL: {desc}")


# --- AddAction ---

def test_add_action_apply():
    ir = build_base_ir()
    action = ActionDef(
        entity="Order", name="cancel", status_field="status",
        from_values=("draft", "submitted"), target_value="cancelled",
        conditions=(),
    )
    change = AddAction(action=action)
    result = change.apply(ir, get_dep_graph(ir))

    assert "Order.cancel" in result.new_ir.actions
    assert result.new_ir.actions["Order.cancel"].target_value == "cancelled"
    print("PASS: AddAction apply")


def test_add_action_conflicts():
    action = ActionDef(entity="Order", name="cancel", status_field="status",
                       from_values=("draft",), target_value="cancelled", conditions=())
    change = AddAction(action=action)

    # Conflicts with same action
    assert change.conflicts(AddAction(action=action))
    # Conflicts with remove of same action
    assert change.conflicts(RemoveAction(entity_name="Order", action_name="cancel"))
    # Conflicts with entity deletion
    assert change.conflicts(DeleteEntity(entity_name="Order"))
    # No conflict with different entity
    assert not change.conflicts(DeleteEntity(entity_name="User"))
    print("PASS: AddAction conflicts")


def test_add_action_nl():
    action = ActionDef(
        entity="Order", name="cancel", status_field="status",
        from_values=("draft", "submitted"), target_value="cancelled",
        conditions=(
            Comparison(left=FieldRef(path=["this", "total"]), op=CompOp.GT, right=Literal(value=0)),
        ),
    )
    change = AddAction(action=action)
    desc = change.natural_language_desc()
    assert "cancel" in desc
    assert "Order" in desc
    assert "draft" in desc
    assert "cancelled" in desc
    assert "total" in desc  # From condition
    print(f"PASS: AddAction NL: {desc}")


# --- RemoveAction ---

def test_remove_action_apply():
    ir = build_base_ir()
    change = RemoveAction(entity_name="Order", action_name="submit")
    result = change.apply(ir, get_dep_graph(ir))

    assert "Order.submit" not in result.new_ir.actions
    assert len(result.new_ir.actions) == 0
    print("PASS: RemoveAction apply")


def test_remove_action_conflicts():
    change = RemoveAction(entity_name="Order", action_name="submit")
    assert change.conflicts(AddConditionToAction(entity_name="Order", action_name="submit",
                                                  condition=Comparison(left=FieldRef(path=["this", "total"]),
                                                                       op=CompOp.GT, right=Literal(value=0))))
    assert change.conflicts(RemoveConditionFromAction(entity_name="Order", action_name="submit", condition_index=0))
    assert not change.conflicts(RemoveAction(entity_name="Order", action_name="cancel"))
    print("PASS: RemoveAction conflicts")


# --- AddConditionToAction ---

def test_add_condition_apply():
    ir = build_base_ir()
    new_cond = Comparison(left=FieldRef(path=["this", "title"]), op=CompOp.NEQ, right=Literal(value=""))
    change = AddConditionToAction(entity_name="Order", action_name="submit", condition=new_cond)
    result = change.apply(ir, get_dep_graph(ir))

    submit = result.new_ir.actions["Order.submit"]
    assert len(submit.conditions) == 2  # Original + new
    assert isinstance(submit.conditions[1], Comparison)
    print("PASS: AddConditionToAction apply")


def test_add_condition_conflicts():
    cond = Comparison(left=FieldRef(path=["this", "total"]), op=CompOp.GT, right=Literal(value=0))
    change = AddConditionToAction(entity_name="Order", action_name="submit", condition=cond)
    assert change.conflicts(RemoveAction(entity_name="Order", action_name="submit"))
    assert change.conflicts(DeleteEntity(entity_name="Order"))
    assert not change.conflicts(RemoveAction(entity_name="Order", action_name="cancel"))
    print("PASS: AddConditionToAction conflicts")


def test_add_condition_nl():
    cond = Comparison(left=FieldRef(path=["this", "total"]), op=CompOp.GTE, right=Literal(value=10))
    change = AddConditionToAction(entity_name="Order", action_name="submit", condition=cond)
    desc = change.natural_language_desc()
    assert "submit" in desc
    assert "Order" in desc
    assert "total" in desc
    print(f"PASS: AddConditionToAction NL: {desc}")


# --- RemoveConditionFromAction ---

def test_remove_condition_apply():
    ir = build_base_ir()
    # Submit has 1 condition. Remove it.
    change = RemoveConditionFromAction(entity_name="Order", action_name="submit", condition_index=0)
    result = change.apply(ir, get_dep_graph(ir))

    submit = result.new_ir.actions["Order.submit"]
    assert len(submit.conditions) == 0
    print("PASS: RemoveConditionFromAction apply")


def test_remove_condition_out_of_range():
    ir = build_base_ir()
    # Index out of range should be a no-op (not crash)
    change = RemoveConditionFromAction(entity_name="Order", action_name="submit", condition_index=99)
    result = change.apply(ir, get_dep_graph(ir))
    assert len(result.new_ir.actions["Order.submit"].conditions) == 1  # Unchanged
    print("PASS: RemoveConditionFromAction out of range")


# --- Chained changes ---

def test_chained_changes():
    """Apply multiple changes sequentially."""
    ir = build_base_ir()
    dep = get_dep_graph(ir)

    # 1. Add enum value "processing"
    ir = AddEnumValue(enum_name="OrderStatus", new_value="processing").apply(ir, dep).new_ir
    assert "processing" in ir.enums["OrderStatus"].values

    # 2. Add a "process" action
    action = ActionDef(entity="Order", name="process", status_field="status",
                       from_values=("submitted",), target_value="processing", conditions=())
    ir = AddAction(action=action).apply(ir, get_dep_graph(ir)).new_ir
    assert "Order.process" in ir.actions

    # 3. Add condition to process action
    cond = Comparison(left=FieldRef(path=["this", "total"]), op=CompOp.GTE, right=Literal(value=10))
    ir = AddConditionToAction(entity_name="Order", action_name="process", condition=cond).apply(ir, get_dep_graph(ir)).new_ir
    assert len(ir.actions["Order.process"].conditions) == 1

    # 4. Remove the condition
    ir = RemoveConditionFromAction(entity_name="Order", action_name="process", condition_index=0).apply(ir, get_dep_graph(ir)).new_ir
    assert len(ir.actions["Order.process"].conditions) == 0

    # 5. Remove the process action
    ir = RemoveAction(entity_name="Order", action_name="process").apply(ir, get_dep_graph(ir)).new_ir
    assert "Order.process" not in ir.actions

    print("PASS: Chained changes")


# --- DeleteEntity should also remove associated actions ---

def test_delete_entity_removes_actions():
    """When an entity is deleted, its actions should also be removed."""
    ir = build_base_ir()
    dep = get_dep_graph(ir)

    change = DeleteEntity(entity_name="Order")
    result = change.apply(ir, dep)

    # Entity and its actions should be gone
    assert "Order" not in result.new_ir.entities
    assert "Order.submit" not in result.new_ir.actions
    print("PASS: DeleteEntity removes actions")


def test_delete_field_removes_actions():
    """Deleting the status_field should remove associated actions."""
    ir = build_base_ir()
    dep = get_dep_graph(ir)
    change = DeleteField(entity_name="Order", field_name="status")
    result = change.apply(ir, dep)

    assert "status" not in result.new_ir.entities["Order"].fields
    assert "Order.submit" not in result.new_ir.actions
    print("PASS: DeleteField removes actions using that field")


def test_rename_field_updates_actions():
    """Renaming the status_field should update action references."""
    ir = build_base_ir()
    dep = get_dep_graph(ir)

    from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import RenameField
    change = RenameField(entity_name="Order", old_field="status", new_field="order_state")
    result = change.apply(ir, dep)

    assert "order_state" in result.new_ir.entities["Order"].fields
    assert result.new_ir.actions["Order.submit"].status_field == "order_state"
    print("PASS: RenameField updates action status_field")


def test_rename_entity_updates_actions():
    """Renaming an entity should update action references."""
    ir = build_base_ir()
    dep = get_dep_graph(ir)

    from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import RenameEntity
    change = RenameEntity(old_name="Order", new_name="PurchaseOrder")
    result = change.apply(ir, dep)

    assert "Order" not in result.new_ir.entities
    assert "PurchaseOrder" in result.new_ir.entities
    assert "Order.submit" not in result.new_ir.actions
    assert "PurchaseOrder.submit" in result.new_ir.actions
    assert result.new_ir.actions["PurchaseOrder.submit"].entity == "PurchaseOrder"
    print("PASS: RenameEntity updates actions")


if __name__ == "__main__":
    print("=" * 60)
    print("Testing Action Change Specs")
    print("=" * 60)

    test_add_enum_field_apply()
    test_add_enum_field_existing_enum()
    test_add_enum_field_conflicts()
    test_add_enum_field_nl()

    test_add_enum_value_apply()
    test_add_enum_value_conflicts()
    test_add_enum_value_nl()

    test_add_action_apply()
    test_add_action_conflicts()
    test_add_action_nl()

    test_remove_action_apply()
    test_remove_action_conflicts()

    test_add_condition_apply()
    test_add_condition_conflicts()
    test_add_condition_nl()

    test_remove_condition_apply()
    test_remove_condition_out_of_range()

    test_chained_changes()
    test_delete_entity_removes_actions()
    test_delete_field_removes_actions()
    test_rename_field_updates_actions()
    test_rename_entity_updates_actions()

    print("\n" + "=" * 60)
    print("ALL CHANGE TESTS PASSED")
    print("=" * 60)
