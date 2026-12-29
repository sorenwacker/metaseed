"""The BrAPI server the live tests (marked ``network``) run against.

``BRAPI_URL`` names it; ``brapi_instance/run.sh`` sets it to the throwaway
reference test server it starts, which is what a release tests. Unset, the
tests reach the public reference server.
"""

from __future__ import annotations

import os

LIVE_URL = os.environ.get("BRAPI_URL", "https://test-server.brapi.org/brapi/v2")
