"""The specification exporter's import path before 0.83 (#573).

The exporter lives in :mod:`metaseed.specs.documentation`. CropXR's
metadata-models scripts import it from here and allow any metaseed below 1, so
this path re-exports it rather than breaking them in a minor release.
"""

from __future__ import annotations

from metaseed.specs.documentation import (
    profile_fields_csv,
    profile_markdown,
    profile_workbook,
)

__all__ = ["profile_fields_csv", "profile_markdown", "profile_workbook"]
