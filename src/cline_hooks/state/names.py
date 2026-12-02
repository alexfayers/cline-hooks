"""Each tool's repo, package and command name, read from the `repos.json` registry that the CI repo syncs.

llm-prompts, cline-hooks and mcp-memory each keep a copy of this module next to `repos.json`.
The sync fills in the id of ``OWN``. Each ``id`` in ``repos.json`` never changes.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import NamedTuple


class Tool(NamedTuple):
    """The names of one tool."""

    repo: str
    package: str
    command: str


_REGISTRY = Path(__file__).with_name("repos.json")
_REPOS = json.loads(_REGISTRY.read_text("utf-8"))["repos"]
_TOOLS = {e["id"]: Tool(e["repo"], e["package"], e["command"]) for e in _REPOS}
PROMPTS = _TOOLS["prompts"]
HOOKS = _TOOLS["hooks"]
MEMORY = _TOOLS["memory"]
OWN = _TOOLS["hooks"]
