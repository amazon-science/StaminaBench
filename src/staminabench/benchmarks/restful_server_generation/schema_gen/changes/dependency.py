"""Dependency graph builder"""

from typing import Set, Tuple
from .model import DepGraph, ArtifactId
from ..ir.model import IR, ScopeAll, ScopeEntity


class DepBuilder:
    def build(self, ir: IR) -> DepGraph:
        """Build dependency graph from IR"""
        graph = DepGraph()

        # Add nodes for all artifacts
        for entity_name in ir.entities:
            entity_id = ArtifactId("entity", entity_name)

            # Entity -> Field edges
            for field_name in ir.entities[entity_name].fields:
                field_id = ArtifactId("field", f"{entity_name}.{field_name}")
                graph.add_edge(entity_id, field_id)

        # Add analytics endpoint dependencies
        for endpoint in ir.analytics:
            # Use path as the identifier
            endpoint_id = ArtifactId("op", endpoint.path)

            # Get touched entities/fields from endpoint
            touched_entities, touched_fields = self._analyze_endpoint(endpoint, ir)

            # Add edges: Entity/Field -> Endpoint
            for entity_name in touched_entities:
                entity_id = ArtifactId("entity", entity_name)
                graph.add_edge(entity_id, endpoint_id)

            for entity_name, field_name in touched_fields:
                field_id = ArtifactId("field", f"{entity_name}.{field_name}")
                graph.add_edge(field_id, endpoint_id)

        return graph

    def _analyze_endpoint(
        self, endpoint, ir: IR
    ) -> Tuple[Set[str], Set[Tuple[str, str]]]:
        """Analyze analytics endpoint to find touched entities and fields"""
        touched_entities = set()
        touched_fields = set()

        # Use actual scope information
        if isinstance(endpoint.scope, (ScopeAll, ScopeEntity)):
            entity_name = endpoint.scope.entity
            if entity_name in ir.entities:
                touched_entities.add(entity_name)

                # Parse expression to find which fields are actually used
                used_fields = self._extract_fields_from_expression(endpoint.expr_src)
                for field_name in used_fields:
                    # Verify field exists in entity
                    if field_name in ir.entities[entity_name].fields:
                        touched_fields.add((entity_name, field_name))

        return touched_entities, touched_fields

    def _extract_fields_from_expression(self, expr: str) -> Set[str]:
        """Extract all field names referenced in an operation expression

        Examples:
            count($) → []
            sum(map($, .score)) → [score]
            max(map($, .score_renamed)) → [score_renamed]
            sum(map(filter($, .active), .score)) → [active, score]
        """
        import re
        fields = set()

        # Find all patterns like .field_name in the expression
        # This regex looks for a dot followed by word characters (field name)
        matches = re.findall(r'\.(\w+)', expr)
        fields.update(matches)

        return fields
