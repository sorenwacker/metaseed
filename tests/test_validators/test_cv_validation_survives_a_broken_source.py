"""A broken vocabulary configuration is not a verdict on the data (260816).

A source that cannot even be built — a malformed local vocabulary file, say —
is a configuration problem, not a verdict on any value. `validate_cv_terms` once
resolved the source unguarded and raised out of a function declared to return
`list[ValidationError]`, and so out of its callers `pride.validate_cv` and
`metabolights.validate_cv`. The configured sources now answer every question
"could not be asked" instead (#697), so nothing raises and each term is
reported not checked, which does not block (#702).
"""

from __future__ import annotations

from metaseed.validators.cv import validate_cv_terms


def test_a_source_that_cannot_be_built_does_not_raise(tmp_path, monkeypatch) -> None:
    (tmp_path / "bad.json").write_text("{broken", encoding="utf-8")
    monkeypatch.setenv("METASEED_VOCABULARIES", str(tmp_path))

    findings = validate_cv_terms([("sample.organism", "NCBITaxon:9606")])

    assert [(f.rule, f.blocks) for f in findings] == [
        ("cv_compliance_not_checked", False)
    ], findings


def test_a_supplied_source_is_still_used() -> None:
    class _Absent:
        def get_term_sync(self, term_id: str) -> object | None:
            return None

        def has_ontology_sync(self, ontology_id: str) -> bool | None:
            return True

    errors = validate_cv_terms(
        [("sample.organism", "NCBITaxon:0000")], service=_Absent()
    )

    assert len(errors) == 1
    assert errors[0].rule == "cv_compliance"
