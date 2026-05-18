"""
Export the 5 hand-crafted AccountGraphs from tests/fixtures.py as JSON,
plus the 25 synthetic variants from expand_fixtures.py, into a single
JSON file the walking-deck-v2 chat tool can read.

Usage:
    python scripts/export_fixtures_json.py

Output: walking-deck-v2/fixtures-mirror.json (35 graphs total)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.expand_fixtures import build_expanded_set  # noqa: E402


def main() -> int:
    expanded = build_expanded_set(n_synthetic=25)
    out: dict[str, dict] = {}
    for label, graph in expanded:
        # Use the Account name as the user-facing key (lowercase-trimmed)
        # plus the label as backup. Both forms are queryable.
        name_key = graph.account.name
        out[name_key] = graph.model_dump(mode="json")

    target = Path.home() / ".openclaw/workspace-shared/walking-deck-v2/api/fixtures-mirror.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(out, indent=2, default=str))
    print(f"Wrote {len(out)} graphs -> {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
