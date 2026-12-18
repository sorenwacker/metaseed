"""The comparison report: what a dataset meets when its profile changes (#768).

Two profiles are reported from :func:`metaseed.specs.compare.compare_specs`,
the comparison the save check and the MCP ``spec_compare`` tool use, so every
surface describes a change in the same words: the version bump first, then the
changes that break a dataset, the compatible ones by entity, and the metadata
changes as counts. Three or more profiles keep the matrix of
:mod:`metaseed.specs.merge.reports`. :func:`comparison_report` picks between
them for ``metaseed compare`` and the web interface's downloads.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Self

from metaseed.specs.compare import ChangeKind, SpecChange, SpecComparison, compare_specs
from metaseed.specs.merge.reports import (
    REPORT_STYLES,
    CSVReportGenerator,
    HTMLReportGenerator,
    MarkdownReportGenerator,
    safe_html,
)
from metaseed.specs.versioning import bump_satisfies, declared_bump

if TYPE_CHECKING:
    from metaseed.specs.loader import SpecLoader
    from metaseed.specs.schema import ProfileSpec

_STRONG = re.compile(r"\*\*(.+?)\*\*")
"""Markdown emphasis in a sentence, which the web page renders as bold."""

_RULE_KINDS = frozenset(
    {
        ChangeKind.VALIDATION_RULE_ADDED,
        ChangeKind.VALIDATION_RULE_REMOVED,
        ChangeKind.VALIDATION_RULE_CHANGED,
        ChangeKind.RULE_PREDICATE_ADDED,
        ChangeKind.RULE_PREDICATE_NARROWED_COUNT,
        ChangeKind.RULE_PREDICATE_CHANGED,
        ChangeKind.RULE_PREDICATE_REMOVED,
    }
)
_PROFILE_KINDS = frozenset(
    {ChangeKind.ROOT_ENTITY_CHANGED, ChangeKind.PROFILE_METADATA_CHANGED}
)

_PAIR = 2
"""Two profiles get the change report; more get the matrix."""

CSV_COLUMNS = ("target", "kind", "compatibility", "attribute", "old", "new")
"""The columns of the two-profile CSV, one row per change."""


def _group(change: SpecChange) -> str:
    """What a change is shown under: its entity, the profile, or the rules."""
    if change.kind in _RULE_KINDS:
        return "Validation rules"
    if change.kind in _PROFILE_KINDS:
        return "Profile"
    return change.target.split(".", 1)[0]


def _cell(value: Any) -> str:
    """A change's old or new value as one CSV cell."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return json.dumps(value, sort_keys=True, default=str)


@dataclass(frozen=True)
class _Section:
    """One part of the report: a heading, sentences, and grouped lines."""

    heading: str
    sentences: tuple[str, ...] = ()
    groups: tuple[tuple[str | None, tuple[str, ...]], ...] = ()
    table: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class ChangeReport:
    """The report on two profiles, the second read as a successor of the first.

    Attributes:
        old_id: The first profile as ``name/version``.
        new_id: The second profile as ``name/version``.
        old: The first profile.
        new: The second profile.
        comparison: Every classified change between them.
    """

    old_id: str
    new_id: str
    old: ProfileSpec
    new: ProfileSpec
    comparison: SpecComparison

    @classmethod
    def of(cls, old: ProfileSpec, new: ProfileSpec) -> Self:
        """Compare ``old`` with ``new`` and hold the result for rendering."""
        return cls(
            f"{old.name}/{old.version}",
            f"{new.name}/{new.version}",
            old,
            new,
            compare_specs(old, new),
        )

    @property
    def title(self) -> str:
        """The report's heading: which profile became which."""
        return f"{self.old_id} → {self.new_id}"

    def _bump_sentences(self) -> tuple[str, ...]:
        if self.old.name != self.new.name:
            return (
                f"{self.old.name} and {self.new.name} are different profiles, so no "
                f"version bump applies. The breaking changes are what a dataset "
                f"built for {self.old_id} can fail under {self.new_id}.",
            )
        required = self.comparison.required_bump
        try:
            declared = declared_bump(self.old.version, self.new.version)
        except ValueError:
            return (f"Required: **{required}**.",)
        if declared == "downgrade":
            judged = f"{self.new.version} sorts before {self.old.version}"
        elif bump_satisfies(declared, required):
            judged = f"{declared}, which is enough"
        else:
            judged = f"{declared}, which is not enough"
        return (
            f"Required: **{required}**.",
            f"Declared by the version numbers: {judged}.",
        )

    def _sections(self) -> list[_Section]:
        changes = self.comparison.changes
        if not changes:
            return [
                _Section("Version bump", self._bump_sentences()),
                _Section("Changes", ("The two profiles have the same content.",)),
            ]
        breaking = self.comparison.breaking
        compatible = [c for c in self.comparison.compatible if not c.metadata]
        metadata = [c for c in changes if c.metadata]
        by_group: dict[str, list[str]] = {}
        for change in compatible:
            by_group.setdefault(_group(change), []).append(change.message)
        counts = Counter(c.attribute or "" for c in metadata)
        return [
            _Section("Version bump", self._bump_sentences()),
            _Section(
                f"Breaking changes ({len(breaking)})",
                () if breaking else ("None.",),
                ((None, tuple(c.message for c in breaking)),) if breaking else (),
            ),
            _Section(
                f"Compatible changes ({len(compatible)})",
                () if compatible else ("None.",),
                tuple(
                    (group, tuple(lines)) for group, lines in sorted(by_group.items())
                ),
            ),
            _Section(
                f"Metadata changes ({len(metadata)})",
                (
                    "They cannot invalidate a dataset; the CSV lists each one."
                    if metadata
                    else "None.",
                ),
                table=tuple(
                    (name, str(n))
                    for name, n in sorted(counts.items(), key=lambda i: (-i[1], i[0]))
                ),
            ),
        ]

    def markdown(self) -> str:
        """The report as Markdown."""
        lines = [f"# {self.title}"]
        for section in self._sections():
            lines += ["", f"## {section.heading}"]
            if section.sentences:
                lines += ["", " ".join(section.sentences)]
            for group, items in section.groups:
                if group is not None:
                    lines += ["", f"### {group}"]
                lines += ["", *(f"- {item}" for item in items)]
            if section.table:
                lines += ["", "| Attribute | Changes |", "| --- | --- |"]
                lines += [f"| {name} | {n} |" for name, n in section.table]
        return "\n".join(lines)

    def html(self) -> str:
        """The report as a web page, every profile value escaped."""
        lines = [
            "<!DOCTYPE html>",
            "<html>",
            "<head>",
            "<meta charset='utf-8'>",
            f"<title>{safe_html(self.title)}</title>",
            REPORT_STYLES,
            "</head>",
            "<body>",
            f"<h1>{safe_html(self.title)}</h1>",
        ]
        for section in self._sections():
            lines.append(f"<h2>{safe_html(section.heading)}</h2>")
            if section.sentences:
                text = safe_html(" ".join(section.sentences))
                bold = _STRONG.sub(r"<strong>\1</strong>", text)
                lines.append(f"<p>{bold}</p>")
            for group, items in section.groups:
                if group is not None:
                    lines.append(f"<h3>{safe_html(group)}</h3>")
                lines.append("<ul>")
                lines += [f"<li>{safe_html(item)}</li>" for item in items]
                lines.append("</ul>")
            if section.table:
                lines.append("<table><tr><th>Attribute</th><th>Changes</th></tr>")
                lines += [
                    f"<tr><td>{safe_html(name)}</td><td>{n}</td></tr>"
                    for name, n in section.table
                ]
                lines.append("</table>")
        lines += ["</body>", "</html>"]
        return "\n".join(lines)

    def csv(self) -> str:
        """Every change, one row each, metadata changes included."""
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(CSV_COLUMNS)
        for change in self.comparison.changes:
            writer.writerow(
                [
                    change.target,
                    change.kind.value,
                    change.compatibility.value,
                    change.attribute or "",
                    _cell(change.old),
                    _cell(change.new),
                ]
            )
        return output.getvalue()


def comparison_report(
    profiles: list[tuple[str, str]],
    format: str,
    loader: SpecLoader | None = None,
) -> str:
    """The report ``metaseed compare`` and the web downloads give.

    Args:
        profiles: ``(name, version)`` pairs, at least two; the first is the base.
        format: ``markdown``, ``csv`` or ``html``; anything else is Markdown.
        loader: Where the profiles are read from; the filesystem when omitted.

    Returns:
        The report text.

    Raises:
        ValueError: If fewer than two profiles are given.
        SpecLoadError: If a profile cannot be loaded.
    """
    from metaseed.specs.loader import SpecLoader
    from metaseed.specs.merge.facade import compare

    if len(profiles) < _PAIR:
        raise ValueError("A comparison report needs at least two profiles")
    kind = format.lower()
    if len(profiles) == _PAIR:
        loader = loader or SpecLoader()
        (old_name, old_version), (new_name, new_version) = profiles
        report = ChangeReport.of(
            loader.load_profile(version=old_version, profile=old_name),
            loader.load_profile(version=new_version, profile=new_name),
        )
        if kind == "csv":
            return report.csv()
        if kind == "html":
            return report.html()
        return report.markdown()
    result = compare(profiles, loader)
    if kind == "csv":
        return CSVReportGenerator(result).generate()
    if kind == "html":
        return HTMLReportGenerator(result).generate()
    return MarkdownReportGenerator(result).generate()
