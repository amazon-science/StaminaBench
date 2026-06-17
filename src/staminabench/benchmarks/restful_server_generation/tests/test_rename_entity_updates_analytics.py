"""Test that renaming an entity/field updates analytics endpoints that reference them"""

import sys
from pathlib import Path

# Add parent directory to path to import modules
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent.parent))

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import (
    IR,
    EntityDef,
    FieldDef,
    AnalyticsEndpoint,
    ScopeAll,
    RefType,
    ListType,
    RelationMeta,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import (
    AddEntity,
    DeleteEntity,
    RenameEntity,
    AddField,
    DeleteField,
    RenameField,
    AddFunction,
    DeleteFunction,
    ChangeFieldType,
    ChangeValueConstraint,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.changes.applier import ChangeApplier


def test_rename_entity_updates_analytics_endpoint_path():
    """Test that renaming an entity updates the analytics endpoint path"""

    # Create an IR with a User entity
    user_entity = EntityDef(
        name="User",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "age": FieldDef(name="age", type="int", required=True, minimum=0, maximum=100),
        }
    )

    # Create an analytics endpoint that uses the User entity
    analytics_endpoint = AnalyticsEndpoint(
        path="/analytics/user/age/avg",
        method="GET",
        scope=ScopeAll(entity="User"),
        params=[],  # No parameters for this simple endpoint
        returns="float",
        expr_src="avg(map($, .age))",
    )

    # Build the IR
    ir = IR(
        schema_version="0.1",
        name="test-schema",
        entities={"User": user_entity},
        enums={},
        analytics=[analytics_endpoint],
    )

    # Verify initial state
    assert "User" in ir.entities
    assert len(ir.analytics) == 1
    assert ir.analytics[0].path == "/analytics/user/age/avg"
    assert ir.analytics[0].scope.entity == "User"

    # Create a RenameEntity change spec
    rename_change = RenameEntity(old_name="User", new_name="Person")

    # Use ChangeApplier to plan and apply the change
    applier = ChangeApplier()
    plan = applier.plan(ir, rename_change, seed=42)
    result = applier.apply(ir, plan)
    new_ir = result.new_ir

    # Verify the entity was renamed
    assert "User" not in new_ir.entities
    assert "Person" in new_ir.entities
    assert new_ir.entities["Person"].name == "Person"

    # Verify the analytics endpoint was updated
    assert len(new_ir.analytics) == 1
    updated_endpoint = new_ir.analytics[0]

    # Check that the path was updated
    assert updated_endpoint.path == "/analytics/person/age/avg", (
        f"Expected path '/analytics/person/age/avg', got '{updated_endpoint.path}'"
    )

    # Check that the scope entity was updated
    assert updated_endpoint.scope.entity == "Person", (
        f"Expected scope entity 'Person', got '{updated_endpoint.scope.entity}'"
    )

    # Verify the expression remains unchanged
    assert updated_endpoint.expr_src == "avg(map($, .age))"

    print("✅ Test passed: Entity rename correctly updates analytics endpoint")


def test_rename_field_updates_analytics_endpoint():
    """Test that renaming a field updates the analytics endpoint path and expression"""

    # Create an IR with a Task entity with a "score" field
    task_entity = EntityDef(
        name="Task",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "score": FieldDef(name="score", type="int", required=True, minimum=0, maximum=100),
        }
    )

    # Create an analytics endpoint that uses the "score" field
    analytics_endpoint = AnalyticsEndpoint(
        path="/analytics/task/score/sum",
        method="GET",
        scope=ScopeAll(entity="Task"),
        params=[],
        returns="int",
        expr_src="sum(map($, .score))",
    )

    # Build the IR
    ir = IR(
        schema_version="0.1",
        name="test-schema",
        entities={"Task": task_entity},
        enums={},
        analytics=[analytics_endpoint],
    )

    # Verify initial state
    assert "Task" in ir.entities
    assert "score" in ir.entities["Task"].fields
    assert len(ir.analytics) == 1
    assert ir.analytics[0].path == "/analytics/task/score/sum"
    assert ir.analytics[0].expr_src == "sum(map($, .score))"

    # Create a RenameField change spec
    rename_change = RenameField(
        entity_name="Task",
        old_field="score",
        new_field="points"
    )

    # Use ChangeApplier to plan and apply the change
    applier = ChangeApplier()
    plan = applier.plan(ir, rename_change, seed=42)
    result = applier.apply(ir, plan)
    new_ir = result.new_ir

    # Verify the field was renamed
    assert "Task" in new_ir.entities
    assert "score" not in new_ir.entities["Task"].fields
    assert "points" in new_ir.entities["Task"].fields
    assert new_ir.entities["Task"].fields["points"].name == "points"

    # Verify the analytics endpoint was updated
    assert len(new_ir.analytics) == 1
    updated_endpoint = new_ir.analytics[0]

    # Check that the path was updated
    assert updated_endpoint.path == "/analytics/task/points/sum", (
        f"Expected path '/analytics/task/points/sum', got '{updated_endpoint.path}'"
    )

    # Check that the expression was updated
    assert updated_endpoint.expr_src == "sum(map($, .points))", (
        f"Expected expression 'sum(map($, .points))', got '{updated_endpoint.expr_src}'"
    )

    # Verify the scope remains unchanged
    assert updated_endpoint.scope.entity == "Task"

    print("✅ Test passed: Field rename correctly updates analytics endpoint path and expression")


def test_add_entity():
    """Test that adding an entity creates it in the IR"""

    # Create an IR with one entity
    user_entity = EntityDef(
        name="User",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "name": FieldDef(name="name", type="string", required=True),
        }
    )

    ir = IR(
        schema_version="0.1",
        name="test-schema",
        entities={"User": user_entity},
        enums={},
        analytics=[],
    )

    # Verify initial state
    assert "User" in ir.entities
    assert "Task" not in ir.entities

    # Create new entity to add
    task_entity = EntityDef(
        name="Task",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "title": FieldDef(name="title", type="string", required=True),
        }
    )

    # Create AddEntity change spec
    add_change = AddEntity(entity=task_entity)

    # Apply the change
    applier = ChangeApplier()
    plan = applier.plan(ir, add_change, seed=42)
    result = applier.apply(ir, plan)
    new_ir = result.new_ir

    # Verify the entity was added
    assert "User" in new_ir.entities
    assert "Task" in new_ir.entities
    assert new_ir.entities["Task"].name == "Task"
    assert "id" in new_ir.entities["Task"].fields
    assert "title" in new_ir.entities["Task"].fields

    print("✅ Test passed: AddEntity correctly adds new entity")


def test_delete_entity():
    """Test that deleting an entity removes it from the IR"""

    # Create an IR with two entities
    user_entity = EntityDef(
        name="User",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "name": FieldDef(name="name", type="string", required=True),
        }
    )

    task_entity = EntityDef(
        name="Task",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "title": FieldDef(name="title", type="string", required=True),
        }
    )

    ir = IR(
        schema_version="0.1",
        name="test-schema",
        entities={"User": user_entity, "Task": task_entity},
        enums={},
        analytics=[],
    )

    # Verify initial state
    assert "User" in ir.entities
    assert "Task" in ir.entities

    # Create DeleteEntity change spec
    delete_change = DeleteEntity(entity_name="Task")

    # Apply the change
    applier = ChangeApplier()
    plan = applier.plan(ir, delete_change, seed=42)
    result = applier.apply(ir, plan)
    new_ir = result.new_ir

    # Verify the entity was deleted
    assert "User" in new_ir.entities
    assert "Task" not in new_ir.entities

    print("✅ Test passed: DeleteEntity correctly removes entity")


def test_add_field():
    """Test that adding a field to an entity works correctly"""

    # Create an IR with one entity
    user_entity = EntityDef(
        name="User",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "name": FieldDef(name="name", type="string", required=True),
        }
    )

    ir = IR(
        schema_version="0.1",
        name="test-schema",
        entities={"User": user_entity},
        enums={},
        analytics=[],
    )

    # Verify initial state
    assert "name" in ir.entities["User"].fields
    assert "age" not in ir.entities["User"].fields

    # Create new field to add
    age_field = FieldDef(name="age", type="int", required=True, minimum=0, maximum=100)

    # Create AddField change spec
    add_change = AddField(entity_name="User", field=age_field)

    # Apply the change
    applier = ChangeApplier()
    plan = applier.plan(ir, add_change, seed=42)
    result = applier.apply(ir, plan)
    new_ir = result.new_ir

    # Verify the field was added
    assert "User" in new_ir.entities
    assert "name" in new_ir.entities["User"].fields
    assert "age" in new_ir.entities["User"].fields
    assert new_ir.entities["User"].fields["age"].type == "int"
    assert new_ir.entities["User"].fields["age"].minimum == 0
    assert new_ir.entities["User"].fields["age"].maximum == 100

    print("✅ Test passed: AddField correctly adds new field")


def test_delete_field():
    """Test that deleting a field from an entity works correctly"""

    # Create an IR with one entity with multiple fields
    user_entity = EntityDef(
        name="User",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "name": FieldDef(name="name", type="string", required=True),
            "age": FieldDef(name="age", type="int", required=True, minimum=0, maximum=100),
        }
    )

    ir = IR(
        schema_version="0.1",
        name="test-schema",
        entities={"User": user_entity},
        enums={},
        analytics=[],
    )

    # Verify initial state
    assert "name" in ir.entities["User"].fields
    assert "age" in ir.entities["User"].fields

    # Create DeleteField change spec
    delete_change = DeleteField(entity_name="User", field_name="age")

    # Apply the change
    applier = ChangeApplier()
    plan = applier.plan(ir, delete_change, seed=42)
    result = applier.apply(ir, plan)
    new_ir = result.new_ir

    # Verify the field was deleted
    assert "User" in new_ir.entities
    assert "name" in new_ir.entities["User"].fields
    assert "age" not in new_ir.entities["User"].fields

    print("✅ Test passed: DeleteField correctly removes field")


def test_add_function():
    """Test that adding an analytics function works correctly"""

    # Create an IR with one entity
    user_entity = EntityDef(
        name="User",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "age": FieldDef(name="age", type="int", required=True, minimum=0, maximum=100),
        }
    )

    ir = IR(
        schema_version="0.1",
        name="test-schema",
        entities={"User": user_entity},
        enums={},
        analytics=[],
    )

    # Verify initial state
    assert len(ir.analytics) == 0

    # Create new analytics endpoint
    analytics_endpoint = AnalyticsEndpoint(
        path="/analytics/user/age/avg",
        method="GET",
        scope=ScopeAll(entity="User"),
        params=[],
        returns="float",
        expr_src="avg(map($, .age))",
    )

    # Create AddFunction change spec
    add_change = AddFunction(endpoint=analytics_endpoint)

    # Apply the change
    applier = ChangeApplier()
    plan = applier.plan(ir, add_change, seed=42)
    result = applier.apply(ir, plan)
    new_ir = result.new_ir

    # Verify the analytics endpoint was added
    assert len(new_ir.analytics) == 1
    assert new_ir.analytics[0].path == "/analytics/user/age/avg"
    assert new_ir.analytics[0].expr_src == "avg(map($, .age))"
    assert new_ir.analytics[0].scope.entity == "User"

    print("✅ Test passed: AddFunction correctly adds analytics endpoint")


def test_delete_function():
    """Test that deleting an analytics function works correctly"""

    # Create an IR with one entity and one analytics endpoint
    user_entity = EntityDef(
        name="User",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "age": FieldDef(name="age", type="int", required=True, minimum=0, maximum=100),
        }
    )

    analytics_endpoint = AnalyticsEndpoint(
        path="/analytics/user/age/avg",
        method="GET",
        scope=ScopeAll(entity="User"),
        params=[],
        returns="float",
        expr_src="avg(map($, .age))",
    )

    ir = IR(
        schema_version="0.1",
        name="test-schema",
        entities={"User": user_entity},
        enums={},
        analytics=[analytics_endpoint],
    )

    # Verify initial state
    assert len(ir.analytics) == 1

    # Create DeleteFunction change spec
    delete_change = DeleteFunction(endpoint_path="/analytics/user/age/avg")

    # Apply the change
    applier = ChangeApplier()
    plan = applier.plan(ir, delete_change, seed=42)
    result = applier.apply(ir, plan)
    new_ir = result.new_ir

    # Verify the analytics endpoint was deleted
    assert len(new_ir.analytics) == 0

    print("✅ Test passed: DeleteFunction correctly removes analytics endpoint")


def test_change_field_type():
    """Test that changing a field type works correctly"""

    # Create an IR with one entity
    user_entity = EntityDef(
        name="User",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "age": FieldDef(name="age", type="int", required=True, minimum=0, maximum=100),
        }
    )

    ir = IR(
        schema_version="0.1",
        name="test-schema",
        entities={"User": user_entity},
        enums={},
        analytics=[],
    )

    # Verify initial state
    assert ir.entities["User"].fields["age"].type == "int"

    # Create ChangeFieldType change spec (change age from int to float)
    change_type = ChangeFieldType(
        entity_name="User",
        field_name="age",
        new_type="float"
    )

    # Apply the change
    applier = ChangeApplier()
    plan = applier.plan(ir, change_type, seed=42)
    result = applier.apply(ir, plan)
    new_ir = result.new_ir

    # Verify the field type was changed
    assert "User" in new_ir.entities
    assert "age" in new_ir.entities["User"].fields
    assert new_ir.entities["User"].fields["age"].type == "float"

    print("✅ Test passed: ChangeFieldType correctly changes field type")


def test_change_value_constraint():
    """Test that changing value constraints works correctly"""

    # Create an IR with one entity
    user_entity = EntityDef(
        name="User",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "age": FieldDef(name="age", type="int", required=True, minimum=0, maximum=100),
        }
    )

    ir = IR(
        schema_version="0.1",
        name="test-schema",
        entities={"User": user_entity},
        enums={},
        analytics=[],
    )

    # Verify initial state
    assert ir.entities["User"].fields["age"].minimum == 0
    assert ir.entities["User"].fields["age"].maximum == 100

    # Create ChangeValueConstraint change spec (change age range to 18-120)
    change_constraint = ChangeValueConstraint(
        entity_name="User",
        field_name="age",
        new_minimum=18,
        new_maximum=120
    )

    # Apply the change
    applier = ChangeApplier()
    plan = applier.plan(ir, change_constraint, seed=42)
    result = applier.apply(ir, plan)
    new_ir = result.new_ir

    # Verify the constraints were changed
    assert "User" in new_ir.entities
    assert "age" in new_ir.entities["User"].fields
    assert new_ir.entities["User"].fields["age"].minimum == 18
    assert new_ir.entities["User"].fields["age"].maximum == 120

    print("✅ Test passed: ChangeValueConstraint correctly updates constraints")


def test_rename_entity_updates_ref_type():
    """Test that renaming an entity updates RefType references in other entities."""

    message_entity = EntityDef(
        name="Message",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "text": FieldDef(name="text", type="string", required=True),
        },
    )

    # Snapshot has a direct RefType reference to Message
    snapshot_entity = EntityDef(
        name="Snapshot",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "latest_message": FieldDef(
                name="latest_message",
                type=RefType(entity="Message", nullable=True),
                required=False,
                nullable=True,
                relation=RelationMeta(kind="many_to_one", inverse="snapshots"),
            ),
        },
    )

    ir = IR(
        schema_version="0.1",
        name="test-schema",
        entities={"Message": message_entity, "Snapshot": snapshot_entity},
        enums={},
        analytics=[],
    )

    # Rename Message -> MessageFinalUpdatedDebug
    rename_change = RenameEntity(old_name="Message", new_name="MessageFinalUpdatedDebug")
    applier = ChangeApplier()
    plan = applier.plan(ir, rename_change, seed=42)
    result = applier.apply(ir, plan)
    new_ir = result.new_ir

    # Entity renamed
    assert "Message" not in new_ir.entities
    assert "MessageFinalUpdatedDebug" in new_ir.entities

    # RefType in Snapshot updated
    ref_field = new_ir.entities["Snapshot"].fields["latest_message"]
    assert isinstance(ref_field.type, RefType)
    assert ref_field.type.entity == "MessageFinalUpdatedDebug", (
        f"Expected RefType entity 'MessageFinalUpdatedDebug', got '{ref_field.type.entity}'"
    )

    print("✅ Test passed: Entity rename updates RefType references")


def test_rename_entity_updates_list_ref_type():
    """Test that renaming an entity updates ListType(of=RefType) references in other entities."""

    message_entity = EntityDef(
        name="Message",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "text": FieldDef(name="text", type="string", required=True),
        },
    )

    # Snapshot has a ListType(of=RefType) reference to Message
    snapshot_entity = EntityDef(
        name="Snapshot",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "messages": FieldDef(
                name="messages",
                type=ListType(of=RefType(entity="Message")),
                required=False,
                nullable=True,
                relation=RelationMeta(kind="one_to_many", inverse="snapshot", on_delete="restrict"),
            ),
        },
    )

    ir = IR(
        schema_version="0.1",
        name="test-schema",
        entities={"Message": message_entity, "Snapshot": snapshot_entity},
        enums={},
        analytics=[],
    )

    # Rename Message -> MessageFinalUpdatedDebug
    rename_change = RenameEntity(old_name="Message", new_name="MessageFinalUpdatedDebug")
    applier = ChangeApplier()
    plan = applier.plan(ir, rename_change, seed=42)
    result = applier.apply(ir, plan)
    new_ir = result.new_ir

    # ListType(of=RefType) in Snapshot updated
    list_field = new_ir.entities["Snapshot"].fields["messages"]
    assert isinstance(list_field.type, ListType)
    assert isinstance(list_field.type.of, RefType)
    assert list_field.type.of.entity == "MessageFinalUpdatedDebug", (
        f"Expected ListType ref entity 'MessageFinalUpdatedDebug', got '{list_field.type.of.entity}'"
    )

    print("✅ Test passed: Entity rename updates ListType(of=RefType) references")


def test_rename_then_delete_removes_orphaned_reference():
    """Test that renaming then deleting an entity correctly removes reference fields.

    This is the scenario from bug report: orphaned_reference_field_after_entity_deletion.md
    Without the rename fix, the delete wouldn't find the reference field because
    it still uses the old entity name.
    """

    data_entry = EntityDef(
        name="DataEntry",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "credits": FieldDef(name="credits", type="float", required=True),
        },
    )

    page = EntityDef(
        name="Page",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "dataentrys": FieldDef(
                name="dataentrys",
                type=ListType(of=RefType(entity="DataEntry")),
                required=False,
                nullable=True,
                relation=RelationMeta(kind="one_to_many", inverse="page", on_delete="restrict"),
            ),
        },
    )

    ir = IR(
        schema_version="0.1",
        name="test-schema",
        entities={"DataEntry": data_entry, "Page": page},
        enums={},
        analytics=[],
    )

    applier = ChangeApplier()

    # Step 1: Rename DataEntry -> DataUpdatedDeprecatedFinal
    rename_change = RenameEntity(old_name="DataEntry", new_name="DataUpdatedDeprecatedFinal")
    plan = applier.plan(ir, rename_change, seed=42)
    result = applier.apply(ir, plan)
    ir_after_rename = result.new_ir

    # Verify reference was updated
    assert ir_after_rename.entities["Page"].fields["dataentrys"].type.of.entity == "DataUpdatedDeprecatedFinal"

    # Step 2: Delete DataUpdatedDeprecatedFinal
    delete_change = DeleteEntity(entity_name="DataUpdatedDeprecatedFinal")
    plan = applier.plan(ir_after_rename, delete_change, seed=42)
    result = applier.apply(ir_after_rename, plan)
    ir_after_delete = result.new_ir

    # DataUpdatedDeprecatedFinal should be gone
    assert "DataUpdatedDeprecatedFinal" not in ir_after_delete.entities

    # Page should still exist but WITHOUT the dataentrys field (it was a reference to deleted entity)
    assert "Page" in ir_after_delete.entities
    assert "dataentrys" not in ir_after_delete.entities["Page"].fields, (
        f"Orphaned reference field 'dataentrys' should have been removed. "
        f"Fields: {list(ir_after_delete.entities['Page'].fields.keys())}"
    )

    print("✅ Test passed: Rename then delete correctly removes orphaned reference fields")


def test_rename_entity_does_not_affect_unrelated_refs():
    """Test that renaming an entity does not modify references to other entities."""

    user_entity = EntityDef(
        name="User",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
        },
    )

    task_entity = EntityDef(
        name="Task",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "assignee": FieldDef(
                name="assignee",
                type=RefType(entity="User"),
                required=True,
                relation=RelationMeta(kind="many_to_one", inverse="tasks"),
            ),
        },
    )

    project_entity = EntityDef(
        name="Project",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
        },
    )

    ir = IR(
        schema_version="0.1",
        name="test-schema",
        entities={"User": user_entity, "Task": task_entity, "Project": project_entity},
        enums={},
        analytics=[],
    )

    # Rename Project (unrelated to Task.assignee which points to User)
    rename_change = RenameEntity(old_name="Project", new_name="ProjectRenamed")
    applier = ChangeApplier()
    plan = applier.plan(ir, rename_change, seed=42)
    result = applier.apply(ir, plan)
    new_ir = result.new_ir

    # Task.assignee should still reference User, not ProjectRenamed
    ref_field = new_ir.entities["Task"].fields["assignee"]
    assert isinstance(ref_field.type, RefType)
    assert ref_field.type.entity == "User", (
        f"Expected RefType entity 'User', got '{ref_field.type.entity}'"
    )

    print("✅ Test passed: Unrelated references not affected by entity rename")


if __name__ == "__main__":
    test_rename_entity_updates_analytics_endpoint_path()
    test_rename_field_updates_analytics_endpoint()
    test_add_entity()
    test_delete_entity()
    test_add_field()
    test_delete_field()
    test_add_function()
    test_delete_function()
    test_change_field_type()
    test_change_value_constraint()
    test_rename_entity_updates_ref_type()
    test_rename_entity_updates_list_ref_type()
    test_rename_then_delete_removes_orphaned_reference()
    test_rename_entity_does_not_affect_unrelated_refs()
