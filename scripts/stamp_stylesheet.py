"""Write each stylesheet part's content hash into its import in style.css.

Run after editing a part (``make stylesheet``; the pre-commit hook of the same
name runs it). A changed part gets a new address, so a browser that cached the
old part fetches it again (docs/architecture/ui-helpers.md, "The stylesheet").
Exits 1 when it changed ``style.css``, so a commit stops for the file to be
added.
"""

from __future__ import annotations

from metaseed.ui_assets import STYLESHEET, stamp_stylesheet


def main() -> None:
    """Stamp the hashes and report whether ``style.css`` changed."""
    if stamp_stylesheet():
        print(f"{STYLESHEET}: part hashes updated, add it to the commit")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
