"""The dataset manager of a web request's session.

``create_app`` composes the web interface with one ``DatasetManagerFactory`` and
puts it on ``app.state``; every route reaches the session's manager through
:func:`resolve_dataset_manager`. It reads the FastAPI application, so it lives
in the web interface; the manager and its factory are the core's
(``metaseed.session.dataset_manager``, ADR 009).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fastapi import FastAPI

    from metaseed.session.dataset_manager import DatasetManager, DatasetManagerFactory
    from metaseed.session.state import AppState


def resolve_dataset_manager(app: FastAPI, state: AppState) -> DatasetManager:
    """The manager for ``state`` from the factory ``app`` was composed with.

    ``create_app`` puts the factory on ``app.state``; it is the only one a
    request uses. A fallback to a default factory once sent imports and loaded
    examples to the default directory of an app composed with its own (#695).

    Args:
        app: FastAPI application built by ``create_app``.
        state: AppState the manager should be tied to.

    Returns:
        A DatasetManager tied to the given state.
    """
    factory: DatasetManagerFactory = app.state.dataset_factory
    return factory.get_manager(state)
