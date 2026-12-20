"""Downloads a page offers, shared by the profile explorer and the Spec Builder editor."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi.responses import Response

from metaseed.specs.documentation import documentation_file

if TYPE_CHECKING:
    from metaseed.specs.schema import ProfileSpec


def documentation_download(spec: ProfileSpec, format_type: str) -> Response:
    """A profile's documentation as a download named ``<profile>-<version>``.

    ``xlsx`` is the workbook, ``csv`` its *Fields* sheet, anything else Markdown;
    the file itself is :func:`metaseed.specs.documentation.documentation_file`.
    """
    fmt = format_type if format_type in ("xlsx", "csv") else "markdown"
    file = documentation_file(spec, fmt)
    return Response(
        content=file.content,
        media_type=file.media_type,
        headers={"Content-Disposition": f'attachment; filename="{file.filename}"'},
    )
