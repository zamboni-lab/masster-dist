"""Preflight an operation and stop instead of executing an invalid workflow."""

from __future__ import annotations

import json

import masster

sample = masster.Sample()
result = masster.agent.execute(sample, "find_iso")
print(json.dumps(result, indent=2))
