"""Fail a pull request whose description names no issue.

Reads the description from ``PR_BODY`` and the branch from ``HEAD_REF``, as
``.github/workflows/issue-link.yml`` sets them. See
docs/development/contributing.md, *Linking a pull request to its issue*.
"""

from __future__ import annotations

import os
import re
import sys

_REFERENCE = r"(?:[\w.-]+/[\w.-]+)?#\d+"
_CLOSES = re.compile(
    rf"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+{_REFERENCE}", re.IGNORECASE
)
_PART_OF = re.compile(rf"\bpart of\s+{_REFERENCE}", re.IGNORECASE)
_NO_ISSUE = re.compile(r"^\s*no issue\.?\s*$", re.IGNORECASE | re.MULTILINE)
_EXEMPT_BRANCHES = ("renovate/", "dependabot/")


def issue_link_problem(body: str, branch: str) -> str | None:
    """Return why a pull request description fails the rule, or None when it passes.

    Args:
        body: The pull request's description.
        branch: The pull request's head branch.

    Returns:
        None when the description names its issue or the branch is an update
        bot's; otherwise the message to show.
    """
    if branch.startswith(_EXEMPT_BRANCHES):
        return None
    if any(pattern.search(body) for pattern in (_CLOSES, _PART_OF, _NO_ISSUE)):
        return None
    return (
        "The pull request description names no issue. Add `Closes #N` when it "
        "finishes issue N, `Part of #N` for one step of a multi-step issue, or "
        "`No issue` on a line of its own."
    )


def main() -> int:
    """Check the pull request the environment describes.

    Returns:
        The process exit status: 0 when the description passes, 1 otherwise.
    """
    problem = issue_link_problem(
        os.environ.get("PR_BODY", ""), os.environ.get("HEAD_REF", "")
    )
    if problem is None:
        return 0
    print(f"::error::{problem}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
