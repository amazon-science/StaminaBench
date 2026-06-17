"""Sampling utilities for schema generation"""

import numpy as np
from typing import List, Set, Union, Optional
from ..rng_utils import ensure_rng

# Base entity names from real-world applications
BASE_ENTITIES = [
    "User",
    "Post",
    "UserSettings",
    "Cat",
    "Dog",
    "Friend",
    "Repository",
    "SavedPage",
    "Comment",
    "Tag",
    "Group",
    "Message",
    "File",
    "Project",
    "Task",
    "Event",
    "Photo",
    "Video",
    "Article",
    "Review",
    "Factory",
    "Environment",
    "Verifier",
    "Follower",
    "Media",
    "DataEntry",
    "DataFrame",
    "Snapshot",
    "Rabbit",
    "Visit",
    "LogEntry",
    "Record",
    "Song",
    "Recording",
    "Page",
    "Entry",
]

# Suffixes for generating more entities
SUFFIXES = [
    "Super",
    "Premium",
    "Admin",
    "Main",
    "Obsolete",
    "Cached",
    "Updated",
    "Stale",
    "Legacy",
    "Temp",
    "Final",
    "Double",
    "Migrated",
    "Fixed",
    "Saved",
    "Removed",
    "Deprecated",
    "Latest",
    "Fresh",
    "Debug",
]

# Field pools by type
STRING_FIELDS = [
    "name",
    "title",
    "description",
    "email",
    "username",
    "status",
    "category",
    "type",
    "label",
    "tag",
]
INT_FIELDS = [
    "age",
    "count",
    "score",
    "level",
    "rank",
    "priority",
    "size",
    "quantity",
    "views",
    "likes",
]
FLOAT_FIELDS = [
    "balance",
    "price",
    "rating",
    "weight",
    "height",
    "temperature",
    "percentage",
    "credits",
    "currency",
    "tax",
]
BOOL_FIELDS = [
    "active",
    "enabled",
    "verified",
    "public",
    "featured",
    "premium",
    "deleted",
    "locked",
    "visible",
    "published",
]
DATETIME_FIELDS = [
    "created",
    "updated",
    "due",
    "start",
    "end",
    "published",
    "scheduled",
    "completed",
    "expired",
    "logged",
]


def sample_entity_names(
    num_entities: int,
    exclude: Set[str] = None,
    rng: Optional[Union[int, np.random.Generator]] = None
) -> List[str]:
    """Generate unique entity names

    Args:
        num_entities: Number of entities to generate
        exclude: Set of names to exclude
        rng: Random number generator (numpy Generator) or seed (int)
    """
    rng = ensure_rng(rng)
    exclude = exclude or set()
    entities = []
    used_names = set(exclude)

    # Start with base entities
    available = [name for name in BASE_ENTITIES if name not in used_names]
    rng.shuffle(available)

    for name in available:
        if len(entities) >= num_entities:
            break
        entities.append(name)
        used_names.add(name)

    # Add suffixed entities if needed
    while len(entities) < num_entities:
        base = rng.choice(BASE_ENTITIES)
        suffix = rng.choice(SUFFIXES)
        name = f"{base}{suffix}"

        if name not in used_names:
            entities.append(name)
            used_names.add(name)
        else:
            # Try versioned names
            for i in range(2, 100):
                versioned = f"{name}V{i}"
                if versioned not in used_names:
                    entities.append(versioned)
                    used_names.add(versioned)
                    break

    return entities[:num_entities]


def sample_new_entity_name(
    old_name: str,
    existing_names: List[str],
    rng: Optional[Union[int, np.random.Generator]] = None
) -> str:
    """Generate a new entity name based on an old one

    Args:
        old_name: The original entity name
        existing_names: List of existing names to avoid
        rng: Random number generator (numpy Generator) or seed (int)
    """
    rng = ensure_rng(rng)

    # 1. split the current name by capitalization
    parts = []
    current_part = ""
    for char in old_name:
        if char.isupper() and current_part:
            parts.append(current_part)
            current_part = char
        else:
            current_part += char
    parts.append(current_part)

    base_name = parts[0]

    # Resample until we get a name that doesn't collide and has a different lowercase form
    existing_lower = {n.lower() for n in existing_names} | {old_name.lower()}
    for _ in range(20):
        num_suffixes = rng.choice([1, 2, 3])
        suffixes = rng.choice(SUFFIXES, size=num_suffixes, replace=False).tolist()
        new_name = "".join([base_name] + suffixes)
        if new_name not in existing_names and new_name.lower() not in existing_lower:
            return new_name

    # Fallback: version suffix guarantees uniqueness
    new_name = "".join([base_name] + suffixes)
    version = 1
    while f"{new_name}V{version}" in existing_names:
        version += 1
    return f"{new_name}V{version}"



# Field suffixes for generating variations
FIELD_SUFFIXES = [
    "improved",
    "optimized",
    "verified",
    "obsolete",
    "stale",
    "cache",
    "fresh",
    "new",
    "updated",
    "enhanced",
    "legacy",
    "temp",
    "final",
    "backup",
    "primary",
    "secondary",
    "active",
    "inactive",
    "current",
    "previous",
    "next",
    "last",
    "first",
    "main",
    "alt",
    "extra",
    "custom",
    "default",
    "special",
    "unique",
    "shared",
    "local",
    "global",
    "public",
    "private",
    "internal",
    "external",
    "raw",
    "processed",
    "flaky",
    "modified",
    "bob",
    "admin",
    "root",
]


def sample_field_name(
    field_type: str,
    exclude: Set[str] = None,
    rng: Optional[Union[int, np.random.Generator]] = None
) -> str:
    """Sample a field name for the given type

    Args:
        field_type: Type of field (string, int, float, bool)
        exclude: Set of field names to exclude
        rng: Random number generator (numpy Generator) or seed (int)
    """
    rng = ensure_rng(rng)
    exclude = exclude or set()

    if field_type == "string":
        pool = STRING_FIELDS
    elif field_type == "int":
        pool = INT_FIELDS
    elif field_type == "float":
        pool = FLOAT_FIELDS
    elif field_type == "bool":
        pool = BOOL_FIELDS
    elif field_type == "datetime":
        pool = DATETIME_FIELDS
    else:
        pool = STRING_FIELDS  # Default fallback

    # Pick base name
    base_name = rng.choice(pool)

    # Add 1 or 2 suffixes
    num_suffixes = rng.choice([1, 2])
    suffixes = rng.choice(FIELD_SUFFIXES, size=num_suffixes, replace=False).tolist()

    # Construct field name
    field_name = "_".join([base_name] + suffixes)

    # If collision, add version suffix
    if field_name in exclude:
        version = 1
        while f"{field_name}_v{version}" in exclude:
            version += 1
        field_name = f"{field_name}_v{version}"

    return field_name


def sample_new_field_name(
    old_name: str,
    existing_names: List[str],
    rng: Optional[Union[int, np.random.Generator]] = None
) -> str:
    """Generate a new field name based on an old one

    Args:
        old_name: The original field name
        existing_names: List of existing field names to avoid
        rng: Random number generator (numpy Generator) or seed (int)
    """
    rng = ensure_rng(rng)

    # 1. split the current name by _, everything after the first _ is a suffix
    segments = old_name.split("_")
    base_name = segments[0]

    # use 1-3 suffixes
    num_suffixes = rng.choice([1, 2, 3])
    suffixes = rng.choice(FIELD_SUFFIXES, size=num_suffixes, replace=False).tolist()

    field_name = "_".join([base_name] + suffixes)

    if field_name in existing_names:
        version = 1
        while f"{field_name}_v{version}" in existing_names:
            version += 1
        field_name = f"{field_name}_v{version}"

    return field_name
