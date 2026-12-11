"""The exporter's pre-0.83 import path keeps working (#573).

CropXR's metadata-models scripts import it and allow any metaseed below 1, so
moving the module to metaseed.specs.documentation must not remove this path.
"""

from __future__ import annotations


def test_the_old_import_path_gives_the_library_exporter() -> None:
    from metaseed.specs import documentation
    from metaseed.ui.services.spec_documentation import (
        profile_fields_csv,
        profile_markdown,
        profile_workbook,
    )

    assert profile_markdown is documentation.profile_markdown
    assert profile_workbook is documentation.profile_workbook
    assert profile_fields_csv is documentation.profile_fields_csv
