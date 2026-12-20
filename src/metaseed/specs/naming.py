"""What a profile, an entity and a field may be called.

The rules the Spec Builder, the CLI and the MCP tools check a name against,
each returning the reason a name is refused, or None.
"""

from __future__ import annotations

import re

#: A profile name: lowercase letters and digits, single hyphens between them.
PROFILE_NAME_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def validate_profile_name(name: str) -> str | None:
    """Validate a profile name against :data:`PROFILE_NAME_PATTERN`.

    An empty name passes: a draft may have none yet, and saving it asks for one.

    Args:
        name: The profile name to validate.

    Returns:
        Error message if invalid, None if valid or empty.
    """
    if not name or PROFILE_NAME_PATTERN.match(name):
        return None
    return (
        f"Profile name '{name}' may hold only lowercase letters, digits and single "
        "hyphens between them, such as my-profile"
    )


def validate_entity_name(name: str) -> str | None:
    """Validate an entity name (PascalCase).

    Args:
        name: The entity name to validate.

    Returns:
        Error message if invalid, None if valid.
    """
    if not name:
        return "Entity name is required"
    if not name[0].isupper():
        return "Entity name must start with uppercase letter (PascalCase)"
    if not name.replace("_", "").isalnum():
        return "Entity name can only contain letters, numbers, and underscores"
    return None


def validate_field_name(name: str) -> str | None:
    """Validate a field name (snake_case).

    Args:
        name: The field name to validate.

    Returns:
        Error message if invalid, None if valid.
    """
    if not name:
        return "Field name is required"
    if not name[0].islower() and name[0] != "_":
        return "Field name must start with lowercase letter or underscore"
    if not name.replace("_", "").replace("-", "").isalnum():
        return "Field name can only contain letters, numbers, underscores, and hyphens"
    return None
