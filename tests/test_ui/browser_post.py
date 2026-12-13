"""Open a posted action in a selenium browser (#656).

Actions that change the session are posted, so ``driver.get`` answers 405.
The form is submitted from a page of the interface itself: posted from
``about:blank`` it carries ``Origin: null`` and the request guard refuses it,
as it would refuse any other site.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait


def post(driver: Any, url: str, timeout: float = 30) -> None:
    """Submit an empty form to ``url`` and wait for the page it leads to."""
    parts = urlsplit(url)
    origin = f"{parts.scheme}://{parts.netloc}"
    if not driver.current_url.startswith(origin):
        driver.get(f"{origin}/")
    page = driver.find_element(By.TAG_NAME, "html")
    driver.execute_script(
        "var f = document.createElement('form');"
        "f.method = 'post'; f.action = arguments[0];"
        "document.body.appendChild(f); f.submit();",
        url,
    )
    WebDriverWait(driver, timeout).until(ec.staleness_of(page))
