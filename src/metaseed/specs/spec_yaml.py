"""The one YAML parser for profile and specification documents.

PyYAML's safe loader keeps the last of two equal keys in a mapping and drops
the first without a message, so a hand edit that adds ``isa_tag: input`` below
``isa_tag: protocol`` loads as ``input`` (#501). :func:`load_spec_yaml` refuses
such a document and names the key and the lines of both occurrences. Every
place that reads a profile or specification document goes through it, so no
entry point decides for itself. See docs/api/schema-specs.md, *Repeated keys*.
"""

from __future__ import annotations

from typing import Any

import yaml
from yaml.constructor import ConstructorError
from yaml.nodes import MappingNode

# libyaml parses a profile about six times faster than the pure-Python parser;
# both accept the same documents. Only the construction step is overridden
# below, and that runs in Python with either.
_BASE_LOADER: type[yaml.SafeLoader] = getattr(yaml, "CSafeLoader", yaml.SafeLoader)

_MERGE_TAG = "tag:yaml.org,2002:merge"


class SpecYamlLoader(_BASE_LOADER):  # type: ignore[misc]
    """A safe loader that refuses a mapping naming the same key twice."""

    def construct_mapping(
        self, node: MappingNode, deep: bool = False
    ) -> dict[Any, Any]:
        """Build a mapping after checking that no key in it repeats.

        Merge keys (``<<: *anchor``) are left out of the check: a key written
        beside a merge overrides the merged value, as YAML defines.

        Args:
            node: The mapping node.
            deep: Whether to construct nested values at once.

        Returns:
            The constructed mapping.

        Raises:
            yaml.constructor.ConstructorError: When a key repeats; the message
                names the key, the line of its first occurrence and, through
                the problem mark, the line of the repeat.
        """
        if isinstance(node, MappingNode):
            _refuse_repeated_keys(self, node)
        mapping: dict[Any, Any] = super().construct_mapping(node, deep=deep)
        return mapping


def _refuse_repeated_keys(loader: SpecYamlLoader, node: MappingNode) -> None:
    """Raise when two keys of ``node`` construct to the same value."""
    first_lines: dict[Any, int] = {}
    for key_node, _ in node.value:
        if key_node.tag == _MERGE_TAG:
            continue
        key = loader.construct_object(key_node, deep=True)
        try:
            first = first_lines.get(key)
        except TypeError:
            # An unhashable key; the base constructor reports it.
            continue
        if first is not None:
            raise ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                f"found repeated key {key!r} (first on line {first})",
                key_node.start_mark,
            )
        first_lines[key] = key_node.start_mark.line + 1


def load_spec_yaml(text: str) -> Any:
    """Parse a profile or specification document, refusing repeated keys.

    Args:
        text: The YAML text.

    Returns:
        The parsed document, as ``yaml.safe_load`` would return it.

    Raises:
        yaml.YAMLError: When the text is not valid YAML or a mapping in it
            names a key twice.
    """
    # What ``yaml.load(text, Loader=SpecYamlLoader)`` does. Called through
    # ``yaml.load``, static analysers see an unsafe load, since they do not
    # follow a loader class to its SafeConstructor base.
    loader = SpecYamlLoader(text)
    try:
        return loader.get_single_data()
    finally:
        loader.dispose()
