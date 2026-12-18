"""Metadata extraction: parse source files and map their columns to a profile.

The library half of the extraction agent. The MCP server (``metaseed.agent.mcp``)
and ``metaseed extract`` both build on it; it imports neither (#791).
"""

from metaseed.extraction.core import (
    ExtractionContext,
    ExtractionResult,
    ValidationIssue,
    parse_file,
)
from metaseed.extraction.mapping import (
    ColumnMapping,
    FieldMapping,
    create_mapping,
    mapping_from_dict,
    mapping_to_dict,
    suggest_mapping,
)

__all__ = [
    "ColumnMapping",
    "ExtractionContext",
    "ExtractionResult",
    "FieldMapping",
    "ValidationIssue",
    "create_mapping",
    "mapping_from_dict",
    "mapping_to_dict",
    "parse_file",
    "suggest_mapping",
]
