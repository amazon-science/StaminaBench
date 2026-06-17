"""Change applier - plans and applies changes to IR"""

from typing import List
from .model import *
from .dependency import DepBuilder
from ..ir.model import IR
from ..ir.fixture_model import FixtureBuilder
from ..ir.test_model import TestSpec


def generate_tests_from_affected_artifacts(
    final_ir: IR, plans: List[AffectedArtifacts]
) -> List[TestSpec]:
    """Generate test specs based on final IR state and affected artifacts

    Args:
        final_ir: The IR after all changes have been applied
        plans: List of AffectedArtifacts tracking what was affected

    Returns:
        List of test specs that validate the final state
    """
    from ..ir.test_model import (
        TestEntityExists,
        TestEntityDeleted,
        TestFieldExists,
        TestFieldDeleted,
        TestAnalyticsEndpointExists,
        TestAnalyticsEndpointDeleted,
    )

    test_specs = []

    # 1. Collect all affected artifacts across all changes
    affected_entities = set()
    affected_fields = set()  # Set of (entity, field) tuples
    affected_ops = set()

    for plan in plans:
        affected_entities.update(plan.affected_entities)
        affected_fields.update(plan.affected_fields)
        affected_ops.update(plan.affected_ops)

    # 2. Generate entity tests based on final state
    for entity_name in affected_entities:
        if entity_name in final_ir.entities:
            # Entity exists in final IR → test that it exists
            test_specs.append(
                TestEntityExists(
                    name=f"test_{entity_name.lower()}_exists",
                    description=f"Test {entity_name} entity exists",
                    entity=entity_name,
                )
            )
        else:
            # Entity doesn't exist in final IR → test that it was deleted
            test_specs.append(
                TestEntityDeleted(
                    name=f"test_{entity_name.lower()}_deleted",
                    description=f"Test {entity_name} entity deleted",
                    entity=entity_name,
                )
            )

    # 3. Generate field tests based on final state
    for entity_name, field_name in affected_fields:
        if entity_name in final_ir.entities:
            entity = final_ir.entities[entity_name]
            if field_name in entity.fields:
                # Field exists → test it exists
                test_specs.append(
                    TestFieldExists(
                        name=f"test_{entity_name.lower()}_{field_name}_exists",
                        description=f"Test {entity_name}.{field_name} field exists",
                        entity=entity_name,
                        field=field_name,
                    )
                )
            else:
                # Field doesn't exist → test it was deleted
                test_specs.append(
                    TestFieldDeleted(
                        name=f"test_{entity_name.lower()}_{field_name}_deleted",
                        description=f"Test {entity_name}.{field_name} field deleted",
                        entity=entity_name,
                        field=field_name,
                    )
                )
        # If entity doesn't exist, skip field tests (entity deletion covers it)

    # 4. Separate analytics ops (paths starting with /) from action ops (Entity.action format)
    analytics_ops = set()
    action_ops = set()
    for op in affected_ops:
        if op.startswith("/"):
            analytics_ops.add(op)
        else:
            action_ops.add(op)

    # 5. Generate analytics endpoint tests
    for endpoint_path in analytics_ops:
        endpoint = None
        for ep in final_ir.analytics:
            if ep.path == endpoint_path:
                endpoint = ep
                break

        if endpoint:
            test_specs.append(
                TestAnalyticsEndpointExists(
                    name=f"test_{endpoint_path.replace('/', '_').strip('_')}_exists",
                    description=f"Test that analytics endpoint {endpoint_path} exists and works",
                    endpoint=endpoint,
                )
            )
        else:
            test_specs.append(
                TestAnalyticsEndpointDeleted(
                    name=f"test_{endpoint_path.replace('/', '_').strip('_')}_deleted",
                    description=f"Test that analytics endpoint {endpoint_path} is deleted",
                    endpoint_path=endpoint_path,
                )
            )

    # Note: action tests are NOT generated here because they are already
    # included by generate_test_specs(ir) in generate_common_test_logic(),
    # which is called by the test generator. Adding them here would create
    # duplicate tests.

    return test_specs


class ChangeApplier:
    def __init__(self):
        self.dep_builder = DepBuilder()
        self.fixture_builder = FixtureBuilder()

    def plan(self, ir: IR, spec: ChangeSpec, seed: int) -> AffectedArtifacts:
        """Plan a change using the ChangeSpec's plan method"""
        graph = self.dep_builder.build(ir)
        return spec.plan(ir, graph, seed)

    def apply(self, ir: IR, plan: AffectedArtifacts) -> ChangeResult:
        """Apply a planned change using the ChangeSpec's apply method"""
        spec = plan.spec
        graph = self.dep_builder.build(ir)

        # Use the ChangeSpec's apply method
        result = spec.apply(ir, graph)

        # Generate fixtures for the new IR
        fixtures = self.fixture_builder.make_baseline(result.new_ir, plan.meta.seed)
        # Tests will be generated later from all plans, so return empty for now
        test_bundle = TestBundle(specs=[], fixtures=fixtures)

        return ChangeResult(new_ir=result.new_ir, plan=plan, tests=test_bundle)
