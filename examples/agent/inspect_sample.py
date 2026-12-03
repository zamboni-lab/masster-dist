"""Inspect a MASSter Sample before an agent selects an operation."""

from __future__ import annotations

import json

import masster

sample = masster.Sample()
print(json.dumps(masster.agent.inspect(sample), indent=2))
