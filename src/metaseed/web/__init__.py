"""Reusable web elements: routers and partials a FastAPI application mounts (ADR 010).

The core does not import this package; an application (metaseed's web
interface, metaseed-hub) composes its elements and supplies what they need
through ports such as :class:`metaseed.web.spec_editor.DraftStore`.
"""
