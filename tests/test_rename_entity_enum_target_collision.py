#!/usr/bin/env python3
"""RenameEntity does not overwrite an enum that already owns the name it derives.

Enum names are entity-prefixed. A renamed entity whose derived enum name is taken keeps its old
enum name. AddEntity raises ValueError when a new enum name is already taken.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import AddEntity, RenameEntity
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import (
    IR, EntityDef, EnumType, FieldDef,
)


def _target_collision_ir():
    """Build an IR in which renaming LessonReview to LessonFeedback hits Lesson's enum."""
    return IR(
        schema_version="1.0", name="t", analytics=[],
        enums={
            "LessonFeedbackStatus": EnumType(
                name="LessonFeedbackStatus", values=["pending", "received"]
            ),
            "LessonReviewStatus": EnumType(
                name="LessonReviewStatus", values=["pending_moderation", "approved"]
            ),
        },
        entities={
            "Lesson": EntityDef(name="Lesson", fields={
                "id": FieldDef(name="id", type="string", primary=True),
                "lesson_feedback_status": FieldDef(
                    name="lesson_feedback_status", type="LessonFeedbackStatus",
                    default="pending",
                ),
            }),
            "LessonReview": EntityDef(name="LessonReview", fields={
                "id": FieldDef(name="id", type="string", primary=True),
                "review_status": FieldDef(
                    name="review_status", type="LessonReviewStatus",
                    default="pending_moderation",
                ),
            }),
        },
    )


def test_rename_entity_keeps_every_enum_default_satisfiable():
    """No field ends up with a default outside its own enum."""
    new_ir = RenameEntity(
        old_name="LessonReview", new_name="LessonFeedback"
    ).apply(_target_collision_ir(), None).new_ir

    for entity in new_ir.entities.values():
        for field_def in entity.fields.values():
            if field_def.type in new_ir.enums and field_def.default is not None:
                assert field_def.default in new_ir.enums[field_def.type].values, (
                    f"{entity.name}.{field_def.name} default {field_def.default!r} is not a "
                    f"member of {field_def.type}"
                )


def test_rename_entity_does_not_clobber_the_colliding_enums_values():
    new_ir = RenameEntity(
        old_name="LessonReview", new_name="LessonFeedback"
    ).apply(_target_collision_ir(), None).new_ir

    assert new_ir.enums["LessonFeedbackStatus"].values == ["pending", "received"]
    # The renamed entity's enum keeps its old name.
    assert "LessonReviewStatus" in new_ir.enums
    assert new_ir.entities["LessonFeedback"].fields["review_status"].type == "LessonReviewStatus"


def test_rename_entity_still_renames_an_enum_when_the_target_is_free():
    """The collision guard must not disable the naming convention in the ordinary case."""
    ir = IR(
        schema_version="1.0", name="t", analytics=[],
        enums={"CatStatus": EnumType(name="CatStatus", values=["a", "b"])},
        entities={"Cat": EntityDef(name="Cat", fields={
            "id": FieldDef(name="id", type="string", primary=True),
            "state": FieldDef(name="state", type="CatStatus", default="a"),
        })},
    )
    new_ir = RenameEntity(old_name="Cat", new_name="Kitten").apply(ir, None).new_ir

    assert "KittenStatus" in new_ir.enums
    assert "CatStatus" not in new_ir.enums
    assert new_ir.entities["Kitten"].fields["state"].type == "KittenStatus"


# --------------------------------------------------------------------------- #
# The same shape at a second site, AddEntity
# --------------------------------------------------------------------------- #

def test_add_entity_refuses_to_overwrite_an_existing_enum():
    """AddEntity raises ValueError when its new enum name is already taken."""
    ir = IR(
        schema_version="1.0", name="t", analytics=[],
        enums={"LessonFeedbackStatus": EnumType(
            name="LessonFeedbackStatus", values=["pending", "received"]
        )},
        entities={"Lesson": EntityDef(name="Lesson", fields={
            "id": FieldDef(name="id", type="string", primary=True),
            "lesson_feedback_status": FieldDef(
                name="lesson_feedback_status", type="LessonFeedbackStatus", default="pending",
            ),
        })},
    )
    new_entity = EntityDef(name="LessonFeedback", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "status": FieldDef(name="status", type="LessonFeedbackStatus", default="approved"),
    })

    with pytest.raises(ValueError, match="LessonFeedbackStatus"):
        AddEntity(entity=new_entity, new_enums={
            "LessonFeedbackStatus": EnumType(
                name="LessonFeedbackStatus", values=["approved", "rejected"]
            )
        }).apply(ir, None)


def test_add_entity_with_a_fresh_enum_still_applies():
    ir = IR(
        schema_version="1.0", name="t", analytics=[], enums={},
        entities={"Lesson": EntityDef(name="Lesson", fields={
            "id": FieldDef(name="id", type="string", primary=True),
        })},
    )
    new_entity = EntityDef(name="Review", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "state": FieldDef(name="state", type="ReviewStatus", default="draft"),
    })
    new_ir = AddEntity(entity=new_entity, new_enums={
        "ReviewStatus": EnumType(name="ReviewStatus", values=["draft", "published"])
    }).apply(ir, None).new_ir

    assert new_ir.enums["ReviewStatus"].values == ["draft", "published"]
    assert "Review" in new_ir.entities
