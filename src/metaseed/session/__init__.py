"""The editing session: the open dataset, its tree and the form-editing state.

The local web interface, the MCP server and metaseed-hub's editor edit one
session, so a tool call and a browser click land in the same dataset. The
session is framework-free and imports no application (ADR 009); its modules are
imported by path: ``state``, ``spec_builder``, ``datasets``,
``dataset_manager``, ``entities`` and ``reconcile``.
"""
