"""A lookup shows the answer to what is typed now, not to an earlier keystroke.

Reported on 261201 with a screenshot: typing 3702 into the NCBI Taxonomy search
listed "rumen bacterium 37H-28A" and "Human papillomavirus 37", the answer to
"37". Each keystroke sent a search and each answer replaced the results, so the
slower answer to the shorter query, arriving last, overwrote the answer to
"3702" (Arabidopsis thaliana, NCBITaxon:3702). The script runs in node against
a stub DOM and a fetch whose answers arrive in the order the test chooses.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

LOOKUP = Path(__file__).resolve().parents[2] / "src/metaseed/ui/static/js/lookup.js"

_HARNESS = r"""
const fs = require('fs');
const vm = require('vm');
const elements = {};
function element() {
    const e = {
        children: [], dataset: {}, className: '', _html: '',
        classList: {add() {}, remove() {}, contains() { return false; }},
        appendChild(child) { this.children.push(child); },
        querySelector() { return {addEventListener() {}}; },
        querySelectorAll() { return []; },
        addEventListener() {}, setAttribute() {},
    };
    Object.defineProperty(e, 'innerHTML', {
        get() { return this._html; },
        set(v) { this._html = v; this.children = []; },
    });
    Object.defineProperty(e, 'textContent', {
        set(v) { this._html = String(v).replace(/&/g, '&amp;').replace(/</g, '&lt;'); },
        get() { return this._html; },
    });
    return e;
}
globalThis.window = globalThis;
globalThis.document = {
    addEventListener() {},
    getElementById(id) { return elements[id] || (elements[id] = element()); },
    createElement() { return element(); },
    querySelector() { return null; },
    querySelectorAll() { return []; },
};
const answers = {};
globalThis.fetch = (url) => new Promise((resolve) => {
    const q = new URL(url, 'http://hub').searchParams.get('q');
    answers[q] = (results) => resolve({json: () => Promise.resolve({results})});
});
vm.runInThisContext(fs.readFileSync(process.argv[1], 'utf8'));
const ORDER = JSON.parse(process.argv[2]);
const RESULTS = {
    '37': [{value: 'NCBITaxon:371778', label: 'rumen bacterium 37H-28A'}],
    '3702': [{value: 'NCBITaxon:3702', label: 'Arabidopsis thaliana'}],
};
loadOntologyModalResults('37');
loadOntologyModalResults('3702');
(async () => {
    for (const q of ORDER) {
        answers[q](RESULTS[q]);
        await new Promise((r) => setTimeout(r, 0));
    }
    const shown = elements['ontology-modal-results'].children.map((c) => c.dataset.value);
    process.stdout.write(JSON.stringify(shown));
})();
"""


def _shown(order: list[str]) -> list[str]:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    out = subprocess.run(
        [node, "-e", _HARNESS, str(LOOKUP), json.dumps(order)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return json.loads(out)


def test_a_slower_answer_to_an_earlier_keystroke_is_dropped() -> None:
    assert _shown(["3702", "37"]) == ["NCBITaxon:3702"]


def test_answers_in_order_show_the_last_query() -> None:
    assert _shown(["37", "3702"]) == ["NCBITaxon:3702"]
