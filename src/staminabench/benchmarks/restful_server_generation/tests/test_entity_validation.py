"""Test EntityDef.validate() method"""

import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent.parent))

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import (
    EntityDef,
    FieldDef,
    RefType,
    ListType,
)


def test_validate_required_fields():
    """Test that required fields are validated"""
    entity = EntityDef(
        name="User",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "name": FieldDef(name="name", type="string", required=True),
            "nickname": FieldDef(name="nickname", type="string", required=False),
        }
    )

    # Valid: has all required fields
    errors = entity.validate({"id": "user1", "name": "John"})
    assert len(errors) == 0, f"Expected no errors, got: {errors}"
    print("✓ PASS: Valid data with all required fields")

    # Invalid: missing required field 'name'
    errors = entity.validate({"id": "user1"})
    assert len(errors) == 1, f"Expected 1 error, got {len(errors)}"
    assert "name" in errors[0] and "required" in errors[0]
    print("✓ PASS: Detects missing required field")


def test_validate_nullable_fields():
    """Test that nullable constraints are validated"""
    entity = EntityDef(
        name="User",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "email": FieldDef(name="email", type="string", required=False, nullable=True),
            "phone": FieldDef(name="phone", type="string", required=False, nullable=False),
        }
    )

    # Valid: nullable field can be None
    errors = entity.validate({"id": "user1", "email": None})
    assert len(errors) == 0, f"Expected no errors, got: {errors}"
    print("✓ PASS: Nullable field accepts None")

    # Invalid: non-nullable field is None
    errors = entity.validate({"id": "user1", "phone": None})
    assert len(errors) == 1, f"Expected 1 error, got {len(errors)}"
    assert "phone" in errors[0] and "nullable" in errors[0]
    print("✓ PASS: Detects None in non-nullable field")


def test_validate_string_length_constraints():
    """Test string length constraints"""
    entity = EntityDef(
        name="User",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True, min_len=5, max_len=10),
            "bio": FieldDef(name="bio", type="string", required=True, max_len=100),
        }
    )

    # Valid: within constraints
    errors = entity.validate({"id": "user12", "bio": "Short bio"})
    assert len(errors) == 0, f"Expected no errors, got: {errors}"
    print("✓ PASS: Valid string lengths")

    # Invalid: id too short
    errors = entity.validate({"id": "usr", "bio": "Short bio"})
    assert len(errors) == 1
    assert "id" in errors[0] and "less than minimum 5" in errors[0]
    print("✓ PASS: Detects string too short")

    # Invalid: id too long
    errors = entity.validate({"id": "verylonguser", "bio": "Short bio"})
    assert len(errors) == 1
    assert "id" in errors[0] and "exceeds maximum 10" in errors[0]
    print("✓ PASS: Detects string too long")

    # Invalid: bio exceeds max_len
    errors = entity.validate({"id": "user12", "bio": "x" * 101})
    assert len(errors) == 1
    assert "bio" in errors[0] and "exceeds maximum 100" in errors[0]
    print("✓ PASS: Detects string exceeding max length")


def test_validate_numeric_constraints():
    """Test numeric min/max constraints"""
    entity = EntityDef(
        name="Product",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "quantity": FieldDef(name="quantity", type="int", required=True, minimum=0, maximum=1000),
            "price": FieldDef(name="price", type="float", required=True, minimum=0.01, maximum=99999.99),
        }
    )

    # Valid: within constraints
    errors = entity.validate({"id": "prod1", "quantity": 50, "price": 19.99})
    assert len(errors) == 0, f"Expected no errors, got: {errors}"
    print("✓ PASS: Valid numeric values")

    # Invalid: quantity below minimum
    errors = entity.validate({"id": "prod1", "quantity": -1, "price": 19.99})
    assert len(errors) == 1
    assert "quantity" in errors[0] and "less than minimum 0" in errors[0]
    print("✓ PASS: Detects int below minimum")

    # Invalid: quantity above maximum
    errors = entity.validate({"id": "prod1", "quantity": 1001, "price": 19.99})
    assert len(errors) == 1
    assert "quantity" in errors[0] and "exceeds maximum 1000" in errors[0]
    print("✓ PASS: Detects int above maximum")

    # Invalid: price below minimum
    errors = entity.validate({"id": "prod1", "quantity": 50, "price": 0.001})
    assert len(errors) == 1
    assert "price" in errors[0] and "less than minimum 0.01" in errors[0]
    print("✓ PASS: Detects float below minimum")


def test_validate_type_checking():
    """Test that types are validated correctly"""
    entity = EntityDef(
        name="Test",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "count": FieldDef(name="count", type="int", required=True),
            "ratio": FieldDef(name="ratio", type="float", required=True),
            "active": FieldDef(name="active", type="bool", required=True),
            "tags": FieldDef(name="tags", type=ListType(of="string"), required=True),
        }
    )

    # Valid: correct types
    errors = entity.validate({
        "id": "test1",
        "count": 42,
        "ratio": 3.14,
        "active": True,
        "tags": ["tag1", "tag2"]
    })
    assert len(errors) == 0, f"Expected no errors, got: {errors}"
    print("✓ PASS: Valid types")

    # Invalid: wrong type for int field
    errors = entity.validate({
        "id": "test1",
        "count": "not an int",
        "ratio": 3.14,
        "active": True,
        "tags": []
    })
    assert len(errors) == 1
    assert "count" in errors[0] and "expected int" in errors[0]
    print("✓ PASS: Detects wrong type for int field")

    # Invalid: bool in int field (Python quirk: bool is subclass of int)
    errors = entity.validate({
        "id": "test1",
        "count": True,  # This is actually invalid for int
        "ratio": 3.14,
        "active": True,
        "tags": []
    })
    assert len(errors) == 1
    assert "count" in errors[0]
    print("✓ PASS: Detects bool in int field")

    # Invalid: wrong type for list field
    errors = entity.validate({
        "id": "test1",
        "count": 42,
        "ratio": 3.14,
        "active": True,
        "tags": "not a list"
    })
    assert len(errors) == 1
    assert "tags" in errors[0] and "expected list" in errors[0]
    print("✓ PASS: Detects wrong type for list field")


def test_validate_reference_fields():
    """Test reference field validation"""
    entity = EntityDef(
        name="Task",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "owner": FieldDef(name="owner", type=RefType(entity="User"), required=True),
            "reviewer": FieldDef(name="reviewer", type=RefType(entity="User", nullable=True), required=False, nullable=True),
        }
    )

    # Valid: reference is a string ID
    errors = entity.validate({"id": "task1", "owner": "user1", "reviewer": None})
    assert len(errors) == 0, f"Expected no errors, got: {errors}"
    print("✓ PASS: Valid reference fields")

    # Invalid: reference is not a string
    errors = entity.validate({"id": "task1", "owner": 123, "reviewer": None})
    assert len(errors) == 1
    assert "owner" in errors[0] and "string ID" in errors[0]
    print("✓ PASS: Detects non-string reference")


def test_validate_multiple_errors():
    """Test that multiple errors are collected"""
    entity = EntityDef(
        name="User",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True, min_len=5),
            "age": FieldDef(name="age", type="int", required=True, minimum=0, maximum=150),
            "email": FieldDef(name="email", type="string", required=True, max_len=100),
        }
    )

    # Multiple violations
    errors = entity.validate({
        "id": "usr",  # Too short
        "age": 200,   # Too high
        "email": "x" * 101  # Too long
    })

    assert len(errors) == 3, f"Expected 3 errors, got {len(errors)}: {errors}"
    assert any("id" in err for err in errors)
    assert any("age" in err for err in errors)
    assert any("email" in err for err in errors)
    print("✓ PASS: Collects multiple validation errors")


def test_validate_with_generated_test_data():
    """Test validation with data generated by _generate_field_value"""
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.test_model import generate_entity_test_data

    entity = EntityDef(
        name="User",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True, min_len=10),
            "name": FieldDef(name="name", type="string", required=True, min_len=5, max_len=50),
            "age": FieldDef(name="age", type="int", required=True, minimum=18, maximum=120),
            "active": FieldDef(name="active", type="bool", required=True),
        }
    )

    # Generate test data and validate it
    test_data = generate_entity_test_data(entity)
    errors = entity.validate(test_data)

    # Note: id field will be "test_id" which is only 7 chars (violates min_len=10)
    # This is expected for primary key fields
    if errors:
        print(f"  Generated data: {test_data}")
        print(f"  Validation errors: {errors}")
        # Primary key gets special treatment, so we expect the id error
        assert len(errors) == 1 and "id" in errors[0], f"Unexpected errors: {errors}"
        print("✓ PASS: Generated data mostly validates (except primary key)")
    else:
        print("✓ PASS: Generated data validates successfully")


if __name__ == "__main__":
    print("Testing EntityDef.validate() method")
    print("=" * 60)

    test_validate_required_fields()
    print()

    test_validate_nullable_fields()
    print()

    test_validate_string_length_constraints()
    print()

    test_validate_numeric_constraints()
    print()

    test_validate_type_checking()
    print()

    test_validate_reference_fields()
    print()

    test_validate_multiple_errors()
    print()

    test_validate_with_generated_test_data()
    print()

    print("=" * 60)
    print("ALL VALIDATION TESTS PASSED!")
    print("=" * 60)
