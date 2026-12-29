"""Write content hashes into style.css and into the templates' static links.

Run after editing a stylesheet part, a script or a template (``make
stylesheet``; the pre-commit hook of the same name runs it). A changed file
gets a new address, so a browser that cached the old one fetches it again
(docs/architecture/ui-helpers.md, "The stylesheet"). ``style.css`` is stamped
first: its own hash, written into the templates, depends on its imports. Exits
1 when it changed a file, so a commit stops for the file to be added.
"""

from __future__ import annotations

from metaseed.ui_assets import STYLESHEET, stamp_static_links, stamp_stylesheet


def main() -> None:
    """Stamp the hashes and report the files that changed."""
    changed = [STYLESHEET] if stamp_stylesheet() else []
    changed += stamp_static_links()
    for path in changed:
        print(f"{path}: hashes updated, add it to the commit")
    if changed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
