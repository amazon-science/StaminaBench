"""Fixture generation for deterministic test data"""

from dataclasses import dataclass, field
from typing import Dict, List, Any, Union, Optional
import numpy as np
from .model import IR, EntityDef, FieldDef, RefType
from .test_model import _generate_field_value
from ..rng_utils import ensure_rng


@dataclass(frozen=True)
class FixtureData:
    """Container for test fixture data"""

    seed_entities: Dict[str, List[Dict[str, Any]]] = field(default_factory=dict)
    seed: int = 42


class FixtureBuilder:
    """Builds deterministic fixtures from IR"""

    def __init__(self):
        self.rng = None  # Will be set in make_baseline
        self.enums = None  # Will be set in make_baseline

    def make_baseline(self, ir: IR, rng: Optional[Union[int, np.random.Generator]] = None) -> FixtureData:
        """Generate baseline fixtures for all entities

        Args:
            ir: The IR schema
            rng: Random number generator (numpy Generator) or seed (int)
        """
        if rng is None:
            rng = 42  # Default seed

        # Store seed if it's an int, otherwise use default for display
        seed = rng if isinstance(rng, int) else 42

        self.rng = ensure_rng(rng)
        self.enums = ir.enums
        fixtures = {}

        # Generate 3 instances per entity for variety
        # Sort entities for deterministic iteration order
        for entity_name, entity in sorted(ir.entities.items()):
            fixtures[entity_name] = self._generate_entity_instances(
                entity, count=3, prefix=entity_name.lower()
            )

        # Link relationships after all entities exist
        self._populate_relationships(fixtures, ir)

        return FixtureData(seed_entities=fixtures, seed=seed)

    def _generate_entity_instances(
        self, entity: EntityDef, count: int = 3, prefix: str = "test"
    ) -> List[Dict[str, Any]]:
        """Generate multiple instances of an entity"""
        instances = []

        for i in range(count):
            # Generate random but deterministic ID
            random_suffix = self.rng.integers(1000, 10000)
            instance = {"id": f"{prefix}_{random_suffix}"}

            # Sort fields for deterministic iteration order
            for field_name, field_def in sorted(entity.fields.items()):
                if field_name == "id":
                    continue

                # Generate field value based on type
                value = self._generate_field_value(field_def, i)
                instance[field_name] = value

            instances.append(instance)

        return instances

    def _generate_field_value(self, field_def: FieldDef, instance_idx: int) -> Any:
        """Generate a value for a field based on its type"""
        # Use unified function with fixture-specific parameters
        return _generate_field_value(
            field_def.name,
            field_def,
            for_code_generation=False,
            instance_idx=instance_idx,
            rng=self.rng,
            enums=self.enums,
        )

    def _populate_relationships(
        self, fixtures: Dict[str, List[Dict[str, Any]]], ir: IR
    ):
        """Populate relationship fields after all entities are created"""
        # Sort entities and fields for deterministic iteration order
        for entity_name, entity in sorted(ir.entities.items()):
            instances = fixtures[entity_name]

            for field_name, field_def in sorted(entity.fields.items()):
                if isinstance(field_def.type, RefType):
                    # This is a reference field
                    target_entity = field_def.type.entity
                    if target_entity in fixtures:
                        target_instances = fixtures[target_entity]

                        # Link first instance to first target, leave others null/empty
                        for i, instance in enumerate(instances):
                            if i == 0 and target_instances:
                                instance[field_name] = target_instances[0]["id"]
                            elif not (
                                isinstance(field_def.type, RefType)
                                and field_def.type.nullable
                            ):
                                # Non-nullable, link to random targets
                                target_idx = self.rng.integers(0, len(target_instances))
                                instance[field_name] = target_instances[target_idx][
                                    "id"
                                ]
                            elif (
                                self.rng.random() < 0.5
                            ):  # 50% chance to link nullable fields
                                target_idx = self.rng.integers(0, len(target_instances))
                                instance[field_name] = target_instances[target_idx][
                                    "id"
                                ]


def generate_fixture_code(fixture_data: FixtureData) -> str:
    """Generate pytest fixture code from FixtureData"""
    fixture_code = f'''import pytest
from typing import Dict, List, Any

@pytest.fixture(scope="session")
def fixture_seed():
    """Deterministic seed for reproducible tests"""
    return {fixture_data.seed}

@pytest.fixture(scope="session") 
def baseline_fixtures(fixture_seed):
    """Baseline test fixtures generated from IR"""
    return {fixture_data.seed_entities}

'''

    # Generate entity-specific fixtures
    for entity_name, instances in fixture_data.seed_entities.items():
        entity_lower = entity_name.lower()
        fixture_code += f'''@pytest.fixture
def {entity_lower}_fixtures(baseline_fixtures):
    """Fixtures for {entity_name} entity"""
    return baseline_fixtures["{entity_name}"]

@pytest.fixture
def sample_{entity_lower}(baseline_fixtures):
    """Single sample {entity_name} for simple tests"""
    return baseline_fixtures["{entity_name}"][0]

'''

    # Generate setup/teardown fixtures
    fixture_code += '''@pytest.fixture
def client():
    """Test client fixture"""
    return TestClient(app)

@pytest.fixture
def clean_database():
    """Clean database before each test"""
    from app.repository import repos
    # Clear all repositories before each test
    for repo in repos.values():
        repo.items.clear()
    yield
    # Cleanup after test if needed
    for repo in repos.values():
        repo.items.clear()

@pytest.fixture
def populated_database(client, baseline_fixtures):
    """Database populated with baseline fixtures"""
    created_entities = {}
    
    # Create all entities from fixtures
    for entity_name, instances in baseline_fixtures.items():
        entity_lower = entity_name.lower()
        created_entities[entity_name] = []
        
        for instance in instances:
            response = client.post(f"/{entity_lower}", json=instance)
            if response.status_code in [200, 201]:
                created_entities[entity_name].append(instance)
    
    yield created_entities
    
    # Cleanup (delete in reverse dependency order)
    for entity_name, instances in created_entities.items():
        entity_lower = entity_name.lower()
        for instance in instances:
            client.delete(f"/{entity_lower}/{instance['id']}")

'''

    return fixture_code
