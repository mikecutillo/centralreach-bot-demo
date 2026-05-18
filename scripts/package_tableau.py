"""Package the Tableau workbook into a portable, self-contained .twbx.

The source .twb (saved by Tableau Desktop) hard-codes an absolute connection
path to data/triage-results.csv on the author's machine. That path breaks the
moment the repo is cloned or moved. This script rewrites the connection to a
package-relative reference and bundles the workbook + its CSV into a single
.twbx that opens in Tableau Desktop or the free Tableau Reader with no setup.

Reproducible: re-run after regenerating data/triage-results.csv to refresh the
published artifact.

    python scripts/package_tableau.py
"""

from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SRC_TWB = REPO / "tableau" / "CentralReach-Triage-Dashboard.twb"
SRC_CSV = REPO / "data" / "triage-results.csv"
OUT_TWBX = REPO / "tableau" / "CentralReach-Triage-Dashboard.twbx"

# The only absolute path in the .twb (the textscan connection `directory`).
# Verified: this exact string is the sole /Users/... reference in the file.
ABSOLUTE_DIR = "/Users/mikecutillo/Documents/centralreach-bot-demo/data"


def main() -> int:
    for p in (SRC_TWB, SRC_CSV):
        if not p.exists():
            print(f"ERROR: missing required file: {p}", file=sys.stderr)
            return 1

    twb_text = SRC_TWB.read_text(encoding="utf-8")

    if ABSOLUTE_DIR not in twb_text:
        # Either already relative, or the connection moved. Don't guess silently.
        print(
            f"ERROR: expected absolute connection path not found in {SRC_TWB.name}.\n"
            f"       Looked for: {ABSOLUTE_DIR}\n"
            f"       The .twb structure changed; update ABSOLUTE_DIR before packaging.",
            file=sys.stderr,
        )
        return 1

    # Rewrite the absolute directory to empty -> Tableau resolves the CSV
    # relative to the workbook, which inside a .twbx is the archive root.
    portable_twb = twb_text.replace(f"directory='{ABSOLUTE_DIR}'", "directory=''")

    if ABSOLUTE_DIR in portable_twb:
        print(
            "ERROR: absolute path still present after rewrite (unexpected quoting?).",
            file=sys.stderr,
        )
        return 1

    # Fail loudly if the rewrite produced invalid XML.
    try:
        ET.fromstring(portable_twb)
    except ET.ParseError as e:
        print(f"ERROR: rewritten .twb is not valid XML: {e}", file=sys.stderr)
        return 1

    # A .twbx is a plain ZIP: workbook at the root, data file alongside it so
    # the now-relative connection (directory='') resolves on open.
    OUT_TWBX.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT_TWBX, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("CentralReach-Triage-Dashboard.twb", portable_twb)
        z.write(SRC_CSV, "triage-results.csv")

    size_kb = OUT_TWBX.stat().st_size / 1024
    with zipfile.ZipFile(OUT_TWBX) as z:
        names = z.namelist()
    print(f"Wrote {OUT_TWBX.relative_to(REPO)} ({size_kb:.0f} KB)")
    print(f"  archive contents: {names}")
    print("  connection rewritten to package-relative (directory='')")
    print("  Verify: open the .twbx in Tableau Desktop / Tableau Reader.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
