"""What a spec's ``pattern`` may be: one the engine that enforces it can compile.

A field's pattern is enforced by its Pydantic model, whose engine is Rust
``regex``: linear time, so a pattern cannot stall validation, and without
lookahead, lookbehind or backreferences. A pattern that engine cannot compile
is refused where it is declared, on a field or a rule, instead of loading and
failing every validation of the entity (#713).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated

from pydantic import StringConstraints, TypeAdapter
from pydantic_core import SchemaError


@lru_cache(maxsize=512)
def _compile(pattern: str) -> None:
    """Build a validator for ``pattern``, as the model factory will.

    Raises:
        SchemaError: The engine cannot compile the pattern.
    """
    TypeAdapter(Annotated[str, StringConstraints(pattern=pattern)])


def enforceable_pattern(pattern: str) -> str:
    """Return ``pattern`` if the validation engine can enforce it.

    Args:
        pattern: The regular expression a spec declares.

    Returns:
        The pattern, unchanged.

    Raises:
        ValueError: The engine cannot compile it; the message names the
            pattern and the engine's reason.
    """
    try:
        _compile(pattern)
    except SchemaError as exc:
        reason = str(exc).strip().splitlines()[-1].strip()
        raise ValueError(
            f"pattern `{pattern}` cannot be enforced: the validation engine "
            "(Rust regex) has no lookahead, lookbehind or backreferences"
            f" ({reason})"
        ) from None
    return pattern
