"""Downloads a page offers, and the one header every download is named by.

The documentation download is shared by the profile explorer and the Spec
Builder editor; :func:`attachment_headers` names every download metaseed, its
plugins and metaseed-hub serve (#863).
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from fastapi.responses import Response

from metaseed.specs.documentation import documentation_file

if TYPE_CHECKING:
    from metaseed.specs.schema import ProfileSpec

#: A run of characters a download's name does not keep, with the hyphens beside it.
_UNSAFE = re.compile(r"-*[^A-Za-z0-9._-]+(?:-*[^A-Za-z0-9._-]+)*-*")


def attachment_headers(filename: str) -> dict[str, str]:
    """The ``Content-Disposition`` header that downloads a file as ``filename``.

    The name holds the user's text (a profile name, a dataset name, a record's
    ``unique_id``). A quote in it would end the ``filename`` parameter and let
    the text add parameters of its own, a newline would split the header, and
    a character outside Latin-1 cannot be sent. So only ASCII letters, digits,
    ``.``, ``_`` and ``-`` are kept; every other run, with the hyphens beside
    it, becomes one ``-``.

    Args:
        filename: The name to download the file as, extension included.

    Returns:
        The header, to pass as a response's ``headers``; the file is named
        ``download`` when nothing of ``filename`` is left.
    """
    cleaned = _UNSAFE.sub("-", filename).strip("-") or "download"
    return {"Content-Disposition": f'attachment; filename="{cleaned}"'}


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
        headers=attachment_headers(file.filename),
    )
