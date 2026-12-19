"""DevSLM's hand-rolled MCP server (JSON-RPC 2.0, revision 2024-11-05).

This ``__init__.py`` exists on purpose: it makes ``mcp`` a *regular* package so
that ``/app/mcp`` (first on ``sys.path``) shadows the identically-named official
``mcp`` SDK, which is pulled in transitively (e.g. by ``semgrep``). Without it,
``mcp`` would be a namespace package and the installed SDK would win, breaking
``from mcp import protocol`` in ``server.py``.
"""
