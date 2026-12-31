"""What an administrator of a live FAIRDOM-SEEK does for the tests that push to one.

A push refuses to place records without its profile's ISA Templates, and only
an administrator can install them. The live suite of the SEEK plugin and the
SEEK tutorial's walk install them through the endpoint SEEK's own admin form
posts to (*Server admin > Enable/disable features > Add default Templates*),
from the file metaseed's **Download ISA Templates** gives: what metaseed writes
is what SEEK must accept. Each test decides itself whether a SEEK is configured.
"""

from __future__ import annotations

import json
import time
from typing import Any


def install_templates_file(seek: Any, document: dict[str, Any], filename: str) -> None:
    """Upload an ISA Templates file as SEEK's admin form does, and wait for its Templates.

    Args:
        seek: A ``SeekClient`` signed in as an administrator.
        document: The file's content, as **Download ISA Templates** writes it.
        filename: The name the file is uploaded under.

    Raises:
        AssertionError: SEEK refused the file, or did not install its Templates
            within two minutes.
    """
    wanted = {t["metadata"]["name"] for t in document["data"]}

    def installed() -> bool:
        return wanted <= {
            row["attributes"]["title"] for row in seek.get("/templates")["data"]
        }

    if installed():
        return
    response = seek._send(
        "POST",
        "/templates/populate_template",
        headers={"Accept": "text/html"},
        files={
            "template_json_file": (filename, json.dumps(document), "application/json")
        },
    )
    assert response.status_code < 400, (
        f"SEEK refused {filename}: {response.status_code}"
    )
    for _ in range(60):
        if installed():
            return
        time.sleep(2)
    raise AssertionError(
        f"SEEK did not install the Templates of {filename}: {sorted(wanted)}"
    )


def install_profile_templates(seek: Any, profile: Any) -> None:
    """Install ``profile``'s ISA Templates, from the file metaseed writes for it."""
    from metaseed.seek.templates import to_isa_template_json

    install_templates_file(
        seek, to_isa_template_json(profile), f"{profile.name}-{profile.version}.json"
    )
