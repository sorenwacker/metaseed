"""Instance-level settings for metaseed, persisted as a small JSON file.

Currently holds the per-adapter enable/disable feature switch. Follows the same
JSON-under-the-user-data-dir pattern as ``FilesystemDatasetRepository``: only
explicit overrides are stored, so an adapter with no stored value falls back to
its default (enabled when its pip extra is installed).
"""

from __future__ import annotations

import contextlib
import json
from typing import TYPE_CHECKING, Any

from metaseed import adapters
from metaseed.paths import get_user_config_path

if TYPE_CHECKING:
    from pathlib import Path

# Upper bound on a stored config value (URLs/keys are short; cap bloat).
_MAX_CONFIG_VALUE_LEN = 4096

# URL schemes that execute script if a stored value is later rendered as a link.
# A config value beginning with one is dropped rather than stored — defence in
# depth alongside the template only linkifying http/https (a service URL or API
# key never legitimately starts with these).
_BLOCKED_SCHEMES = ("javascript:", "data:", "vbscript:", "file:")


class Settings:
    """Read/write instance settings backed by a JSON file.

    The file is created lazily on the first write. Unknown adapter keys are
    rejected so a caller cannot persist arbitrary data (and keys are never used
    as filesystem paths).
    """

    def __init__(self, path: Path | None = None) -> None:
        """Initialize the store.

        Args:
            path: Settings file path; defaults to :func:`get_user_config_path`.
        """
        self._path = path or get_user_config_path()
        self._data = self._load()

    def _load(self) -> dict[str, Any]:
        if not self._path.exists():
            return {}
        try:
            loaded = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return loaded if isinstance(loaded, dict) else {}

    def _save(self) -> None:
        # Write atomically: a crash mid-write must not corrupt settings.json.
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_name(self._path.name + ".tmp")
        tmp.write_text(
            json.dumps(self._data, indent=2, sort_keys=True), encoding="utf-8"
        )
        # This file holds credentials -- a SEEK API key, a hub access token --
        # and the default mode leaves it readable by every account on the
        # machine. Set before the rename so there is no window in which the
        # live file is world-readable.
        with contextlib.suppress(OSError):  # a filesystem without modes
            tmp.chmod(0o600)
        tmp.replace(self._path)

    def adapter_enabled(self, key: str) -> bool:
        """Return whether adapter ``key`` is enabled *and usable*.

        An adapter is enabled when its pip extra is installed AND it is not
        explicitly disabled (default is enabled-when-available). A stored ``True``
        for an adapter whose extra is no longer installed still reads as disabled,
        so callers can trust this without a separate availability check.
        """
        if not adapters.is_known(key):
            return False
        if not adapters.is_available(adapters.get_adapter(key)):
            return False
        override = self._data.get("adapters", {}).get(key)
        if isinstance(override, bool):
            return override
        return True

    def set_adapter_enabled(self, key: str, enabled: bool) -> None:
        """Persist an enable/disable choice for adapter ``key``.

        Raises:
            KeyError: If ``key`` is not a registered adapter.
            ValueError: If enabling an adapter whose extra is not installed.
        """
        info = adapters.get_adapter(key)  # raises KeyError for unknown keys
        if enabled and not adapters.is_available(info):
            raise ValueError(
                f"cannot enable {key!r}: install it with 'pip install metaseed[{info.extra}]'"
            )
        self._data.setdefault("adapters", {})[key] = enabled
        self._save()

    def get_adapter_config(self, key: str) -> dict[str, str]:
        """Return the stored config values for adapter ``key`` (empty if none)."""
        stored = self._data.get("adapter_config", {}).get(key, {})
        return dict(stored) if isinstance(stored, dict) else {}

    def set_adapter_config(self, key: str, values: dict[str, str]) -> None:
        """Persist config values for adapter ``key``.

        Only fields declared in the adapter's ``config_fields`` are stored, and
        for a field chosen from the connection check (``from_check``) its
        ``<key>_title``, the chosen value's name, so a page that runs no check
        can name it; unknown keys, blank values, and values beginning with a
        script-executing URL scheme are dropped. Empty strings clear a field.

        A changed ``url`` drops every stored secret not given in the same call:
        a secret is sent only to the address it was entered for, so pointing
        the adapter elsewhere cannot carry the old token along
        (docs/guides/hub-sync.md). Likewise a changed ``from_check`` value drops
        its stored name unless the same call gives one: the name belongs to the
        value it was stored with.

        Raises:
            KeyError: If ``key`` is not a registered adapter.
        """
        info = adapters.get_adapter(key)  # raises KeyError for unknown keys
        allowed = {f.key for f in info.config_fields} | {
            f"{f.key}_title" for f in info.config_fields if f.from_check
        }
        current = self.get_adapter_config(key)
        if "url" in values and str(values["url"]).strip() != current.get("url", ""):
            for field in info.config_fields:
                if field.secret and field.key not in values:
                    current.pop(field.key, None)
        for field in info.config_fields:
            if not field.from_check or f"{field.key}_title" in values:
                continue
            new_value = str(values.get(field.key, current.get(field.key, ""))).strip()
            if new_value != current.get(field.key, ""):
                current.pop(f"{field.key}_title", None)
        for field_key, value in values.items():
            if field_key not in allowed:
                continue
            text = str(value).strip()[:_MAX_CONFIG_VALUE_LEN]  # bound stored size
            if text and text.lower().startswith(_BLOCKED_SCHEMES):
                continue  # refuse dangerous URL schemes (link-XSS defence)
            if text:
                current[field_key] = text
            else:
                current.pop(field_key, None)
        self._data.setdefault("adapter_config", {})[key] = current
        self._save()
