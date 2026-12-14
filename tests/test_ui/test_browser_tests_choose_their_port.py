"""Browser tests start their server on a port chosen at run time (#552).

A fixed port made the tests run against whatever other application already
listened on it, and fail with that application's answers.
"""

import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
_LITERAL_PORT = re.compile(
    r'"--port",\s*"\d+"|BASE_URL = "http://[^"]*:\d+|^PORT = \d+', re.MULTILINE
)


def test_no_browser_test_names_a_fixed_port() -> None:
    offenders = [
        p.name
        for p in sorted(HERE.rglob("test_*.py"))
        if _LITERAL_PORT.search(p.read_text())
    ]
    assert not offenders, offenders
