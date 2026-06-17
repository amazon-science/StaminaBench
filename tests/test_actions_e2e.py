#!/usr/bin/env python3
"""End-to-end test for business logic (actions on enum fields).

Tests the full pipeline:
1. Build an IR with enum fields and actions
2. Generate GT server code
3. Generate tests
4. Start server, run tests, verify they pass
"""
import subprocess
import sys
import time
import tempfile
import signal
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import (
    IR, EntityDef, FieldDef, EnumType, RefType,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
    ActionDef, Comparison, IsNotNull, FieldRef, Literal, CompOp,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.codegen.generators import (
    generate_models, generate_app, generate_repository,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.schemagen.yaml_export import ir_to_yaml_dict
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.builder import build_ir
from staminabench.benchmarks.restful_server_generation.describe_schema import describe_schema


def build_test_ir() -> IR:
    """Build a simple IR with enum fields and actions for testing."""
    enums = {
        "OrderStatus": EnumType(name="OrderStatus", values=["draft", "submitted", "processing", "cancelled"]),
        "Priority": EnumType(name="Priority", values=["low", "medium", "high"]),
    }

    entities = {
        "Order": EntityDef(name="Order", fields={
            "id": FieldDef(name="id", type="string", primary=True),
            "title": FieldDef(name="title", type="string", required=True),
            "total": FieldDef(name="total", type="float", required=True, minimum=0.0),
            "status": FieldDef(name="status", type="OrderStatus", default="draft"),
            "priority": FieldDef(name="priority", type="Priority", default="low"),
            "notes": FieldDef(name="notes", type="string", required=False, nullable=True),
        }),
    }

    actions = {
        "Order.submit": ActionDef(
            entity="Order",
            name="submit",
            status_field="status",
            from_values=("draft",),
            target_value="submitted",
            conditions=(
                Comparison(
                    left=FieldRef(path=["this", "total"]),
                    op=CompOp.GT,
                    right=Literal(value=0),
                ),
            ),
        ),
        "Order.process": ActionDef(
            entity="Order",
            name="process",
            status_field="status",
            from_values=("submitted",),
            target_value="processing",
            conditions=(),
        ),
        "Order.cancel": ActionDef(
            entity="Order",
            name="cancel",
            status_field="status",
            from_values=("draft", "submitted"),
            target_value="cancelled",
            conditions=(),
        ),
    }

    return IR(
        schema_version="1.0",
        name="test_actions",
        enums=enums,
        entities=entities,
        analytics=[],
        actions=actions,
    )


def test_yaml_roundtrip():
    """Test IR -> YAML -> IR roundtrip preserves actions."""
    ir = build_test_ir()
    yaml_dict = ir_to_yaml_dict(ir)

    # Check actions are in YAML
    assert "actions" in yaml_dict, "actions not in YAML output"
    assert len(yaml_dict["actions"]) == 3, f"Expected 3 actions, got {len(yaml_dict['actions'])}"

    # Parse back
    ir2 = build_ir(yaml_dict)
    assert len(ir2.actions) == 3, f"Expected 3 actions after roundtrip, got {len(ir2.actions)}"
    assert "Order.submit" in ir2.actions
    assert ir2.actions["Order.submit"].target_value == "submitted"
    assert len(ir2.actions["Order.submit"].conditions) == 1

    print("PASS: YAML roundtrip")


def test_nl_description():
    """Test NL description includes actions."""
    ir = build_test_ir()
    desc = describe_schema(ir)

    assert "Actions" in desc, "Actions section missing from NL description"
    assert "submit" in desc, "submit action missing from description"
    assert "cancel" in desc, "cancel action missing from description"
    assert "409" in desc, "409 error code missing from description"

    print("PASS: NL description")
    print("--- NL Description excerpt ---")
    # Print just the actions section
    lines = desc.split("\n")
    in_actions = False
    for line in lines:
        if "# Actions" in line:
            in_actions = True
        elif line.startswith("# ") and in_actions:
            break
        if in_actions:
            print(line)
    print("---")


def test_code_generation():
    """Test that GT server code is generated with action endpoints."""
    ir = build_test_ir()

    models_code = generate_models(ir)
    assert "OrderStatus" in models_code, "OrderStatus enum not in models"
    assert 'status' in models_code, "status field not in models"

    app_code = generate_app(ir)
    assert "/order/{id}/submit" in app_code or "/{id}/submit" in app_code, \
        "submit action endpoint not in app code"
    assert "/order/{id}/cancel" in app_code or "/{id}/cancel" in app_code, \
        "cancel action endpoint not in app code"
    assert "409" in app_code, "409 status code not in app code"
    assert "400" in app_code, "400 status code not in app code"

    print("PASS: Code generation")


def test_test_generation():
    """Test that action tests are generated."""
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.test_model import generate_test_specs

    ir = build_test_ir()
    specs = generate_test_specs(ir)

    # Find action test specs
    action_specs = [s for s in specs if hasattr(s, 'action_name')]
    assert len(action_specs) > 0, "No action test specs generated"

    # Check we have happy path, wrong status, and guard failure tests
    happy = [s for s in action_specs if "happy" in s.description.lower() or "from" in s.name]
    wrong = [s for s in action_specs if "wrong" in s.description.lower() or "wrong" in s.name]
    guard = [s for s in action_specs if "guard" in s.description.lower() or "guard" in s.name]

    assert len(happy) > 0, f"No happy path tests. Action specs: {[s.name for s in action_specs]}"
    assert len(wrong) > 0, f"No wrong status tests. Action specs: {[s.name for s in action_specs]}"
    assert len(guard) > 0, f"No guard failure tests. Action specs: {[s.name for s in action_specs]}"

    print(f"PASS: Test generation ({len(action_specs)} action tests: {len(happy)} happy, {len(wrong)} wrong status, {len(guard)} guard failure)")


def test_gt_server_e2e():
    """Full end-to-end: generate server + tests, start server, run tests."""
    import requests
    ir = build_test_ir()

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        app_dir = tmpdir / "app"
        app_dir.mkdir()

        # Generate server code
        models_code = generate_models(ir)
        app_code = generate_app(ir)
        repo_code = generate_repository(ir)

        (app_dir / "__init__.py").write_text("")
        (app_dir / "models.py").write_text(models_code)
        (app_dir / "main.py").write_text(app_code)
        (app_dir / "repository.py").write_text(repo_code)

        # Start server on a random available port
        import socket
        with socket.socket() as s:
            s.bind(('', 0))
            port = s.getsockname()[1]

        server_proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port), "--host", "127.0.0.1"],
            cwd=str(tmpdir),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        base_url = f"http://127.0.0.1:{port}"

        try:
            # Wait for server to start
            for _ in range(20):
                time.sleep(0.5)
                if server_proc.poll() is not None:
                    raise RuntimeError("Server exited prematurely")
                try:
                    requests.get(f"{base_url}/order", timeout=1)
                    break
                except requests.ConnectionError:
                    continue
            else:
                raise RuntimeError("Server didn't start in time")

            # Manual action tests
            # 1. Create order (should get default status "draft")
            order_data = {"id": "order1", "title": "Test Order", "total": 50.0, "status": "draft", "priority": "low"}
            r = requests.post(f"{base_url}/order", json=order_data)
            assert r.status_code in [200, 201], f"Create order failed: {r.status_code} {r.text}"

            # 2. Submit order (draft -> submitted, total > 0)
            r = requests.post(f"{base_url}/order/order1/submit")
            assert r.status_code == 200, f"Submit failed: {r.status_code} {r.text}"
            r = requests.get(f"{base_url}/order/order1")
            assert r.json()["status"] == "submitted", f"Status not submitted: {r.json()}"

            # 3. Process order (submitted -> processing)
            r = requests.post(f"{base_url}/order/order1/process")
            assert r.status_code == 200, f"Process failed: {r.status_code} {r.text}"
            r = requests.get(f"{base_url}/order/order1")
            assert r.json()["status"] == "processing", f"Status not processing: {r.json()}"

            # 4. Cancel should fail (processing not in cancel's from_values)
            r = requests.post(f"{base_url}/order/order1/cancel")
            assert r.status_code == 400, f"Cancel from processing should be 400, got: {r.status_code}"

            # 5. Create another order and test guard failure (total = 0)
            order2 = {"id": "order2", "title": "Zero Order", "total": 0.0, "status": "draft", "priority": "low"}
            r = requests.post(f"{base_url}/order", json=order2)
            assert r.status_code in [200, 201]

            r = requests.post(f"{base_url}/order/order2/submit")
            assert r.status_code == 409, f"Submit with total=0 should be 409 (guard failure), got: {r.status_code}"

            # 6. Cancel from draft should work
            r = requests.post(f"{base_url}/order/order2/cancel")
            assert r.status_code == 200, f"Cancel from draft should work, got: {r.status_code}"
            r = requests.get(f"{base_url}/order/order2")
            assert r.json()["status"] == "cancelled"

            print("PASS: GT server end-to-end")

        finally:
            server_proc.kill()
            server_proc.wait(timeout=5)


if __name__ == "__main__":
    print("=" * 60)
    print("Testing Business Logic (Actions on Enum Fields)")
    print("=" * 60)

    test_yaml_roundtrip()
    test_nl_description()
    test_code_generation()
    test_test_generation()
    test_gt_server_e2e()

    print("\n" + "=" * 60)
    print("ALL TESTS PASSED")
    print("=" * 60)
