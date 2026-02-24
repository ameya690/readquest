"""Write the OpenAPI schema to ../openapi.json (the Flutter client's contract).

    uv run python scripts/export_openapi.py [--check]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from readquest.main import app

OUT = Path(__file__).resolve().parents[2] / "openapi.json"

spec = json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"
if "--check" in sys.argv:
    if not OUT.exists() or OUT.read_text() != spec:
        print("openapi.json is stale: run `uv run python scripts/export_openapi.py`")
        sys.exit(1)
    print("openapi.json is up to date")
else:
    OUT.write_text(spec)
    print(f"wrote {OUT}")
