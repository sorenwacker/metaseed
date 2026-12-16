"""HTTP client for a metaseed-hub's REST API (``/api``, bearer token).

Requires ``httpx`` (the ``metaseed[hub]`` extra). An ``httpx.Client`` can be
injected for tests; otherwise one is opened per request.
"""

from __future__ import annotations

from http import HTTPStatus
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

try:
    import httpx
except ImportError as _exc:  # pragma: no cover - exercised by the extras gate
    raise ImportError(
        "Hub support requires httpx. Install with: pip install 'metaseed[hub]'"
    ) from _exc

if TYPE_CHECKING:
    from collections.abc import Mapping

DEFAULT_TIMEOUT = 30.0


def _segment(value: str) -> str:
    """``value`` as one URL path segment: a slash or ``..`` in it stays inside it."""
    return quote(value, safe="")


class HubApiError(RuntimeError):
    """The hub answered with an error status."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(f"HTTP {status_code}: {detail}")
        self.status_code = status_code
        self.detail = detail


def client_from_settings(
    config: Mapping[str, str],
    *,
    timeout: float = DEFAULT_TIMEOUT,
    http_client: httpx.Client | None = None,
) -> HubClient:
    """Build a client from the stored ``hub`` adapter config.

    Raises:
        ValueError: If the URL or the token is not configured.
    """
    url = (config.get("url") or "").strip()
    if not url:
        raise ValueError("Hub URL is not configured (set it on the Plugins page)")
    token = (config.get("token") or "").strip()
    if not token:
        raise ValueError(
            "Hub access token is not configured (set it on the Plugins page)"
        )
    return HubClient(url, token, timeout=timeout, http_client=http_client)


class HubClient:
    """The subset of the hub's REST API the push/pull needs."""

    def __init__(
        self,
        url: str,
        token: str,
        *,
        timeout: float = DEFAULT_TIMEOUT,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.url = url.rstrip("/")
        self._token = token
        self._timeout = timeout
        self._http_client = http_client

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/json",
        }
        url = f"{self.url}/api{path}"
        if self._http_client is not None:
            response = self._http_client.request(method, url, headers=headers, **kwargs)
        else:
            with httpx.Client(timeout=self._timeout) as client:
                response = client.request(method, url, headers=headers, **kwargs)
        if response.status_code >= HTTPStatus.BAD_REQUEST:
            try:
                detail = response.json().get("detail", response.text)
            except ValueError:
                detail = response.text
            raise HubApiError(response.status_code, str(detail))
        return response

    def health(self) -> dict[str, Any]:
        """What the hub says about itself, including the version it runs.

        Answered by every hub, old or new, and without a token -- which is how
        a failure elsewhere can be told apart from "this is not a hub".
        """
        data: dict[str, Any] = self._request("GET", "/health").json()
        return data

    def me(self) -> dict[str, Any]:
        """The account and tenant the token acts in."""
        data: dict[str, Any] = self._request("GET", "/me").json()
        return data

    def collaborations(self) -> list[dict[str, Any]]:
        """The collaborations a publish from this token may be addressed to.

        Empty when the hub predates collaborations, when the identity provider
        reported none at the last sign-in, or when that record has gone stale.
        """
        found = self.me().get("collaborations") or []
        return [c for c in found if isinstance(c, dict)]

    def list_datasets(self, tenant_id: str) -> list[dict[str, Any]]:
        """The caller's datasets in ``tenant_id``."""
        rows: list[dict[str, Any]] = self._request(
            "GET", "/datasets", params={"tenant_id": tenant_id}
        ).json()
        return rows

    def get_dataset(self, dataset_id: str) -> dict[str, Any]:
        row: dict[str, Any] = self._request(
            "GET", f"/datasets/{_segment(dataset_id)}"
        ).json()
        return row

    def create_dataset(
        self,
        *,
        tenant_id: str,
        name: str,
        profile: str,
        version: str,
        data: dict[str, Any],
    ) -> dict[str, Any]:
        row: dict[str, Any] = self._request(
            "POST",
            "/datasets",
            json={
                "tenant_id": tenant_id,
                "name": name,
                "profile": profile,
                "version": version,
                "data": data,
            },
        ).json()
        return row

    def update_dataset(
        self, dataset_id: str, *, data: dict[str, Any]
    ) -> dict[str, Any]:
        row: dict[str, Any] = self._request(
            "PATCH", f"/datasets/{_segment(dataset_id)}", json={"data": data}
        ).json()
        return row

    def list_specs(self) -> list[dict[str, Any]]:
        """Every published specification."""
        rows: list[dict[str, Any]] = self._request("GET", "/specs").json()
        return rows

    def get_spec(self, name: str, version: str) -> str:
        """One published specification as its YAML document."""
        return self._request("GET", f"/specs/{_segment(name)}/{_segment(version)}").text

    def push_spec(
        self, yaml_text: str, *, publish: bool = False, audience: str | None = None
    ) -> tuple[dict[str, Any], bool]:
        """Push a profile document: the caller's private draft, or a publication.

        Args:
            yaml_text: The profile as the YAML document metaseed keeps on disk.
            publish: Publish it instead of keeping it as a draft only the
                caller sees.
            audience: With ``publish``, the SRAM collaboration or group URN to
                publish it to; ``None`` reaches every user of the hub. The
                URNs the token may name are those :meth:`collaborations`
                reports.

        Returns:
            The resulting row (with ``visibility`` and ``audience``) and
            whether it was created now (False when the account already held
            exactly this content).
        """
        body: dict[str, Any] = {"yaml": yaml_text, "publish": publish}
        if audience is not None:
            body["audience"] = audience
        response = self._request("POST", "/specs", json=body)
        row: dict[str, Any] = response.json()
        return row, response.status_code == HTTPStatus.CREATED

    def delete_spec_draft(self, name: str, version: str) -> bool:
        """Delete the caller's own draft of ``name`` ``version``.

        Returns:
            False when the caller holds no such draft; True once deleted.

        Raises:
            HubApiError: For any other refusal, such as datasets built on it.
        """
        try:
            self._request("DELETE", f"/specs/{_segment(name)}/{_segment(version)}")
        except HubApiError as exc:
            if exc.status_code == HTTPStatus.NOT_FOUND:
                return False
            raise
        return True

    def unpublish_spec(self, spec_id: str) -> dict[str, Any]:
        """Withdraw a published specification back to a private draft."""
        row: dict[str, Any] = self._request(
            "POST", f"/specs/{_segment(spec_id)}/unpublish"
        ).json()
        return row
