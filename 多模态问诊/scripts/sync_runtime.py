"""Sync the shared ASGI runtime into the separately deployable guide."""

import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
src = root / "backend/reliability.py"
dest = root.parent / "智慧导诊/backend/app/core/reliability.py"
if "--check" in sys.argv:
    if src.read_text(encoding="utf8") != dest.read_text(encoding="utf8"):
        raise SystemExit("Run scripts/sync_runtime.py first")
else:
    dest.write_bytes(src.read_bytes())
