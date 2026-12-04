#!/usr/bin/env python3
"""Copy the practice exams (data/simulados) into every app that ships them.

data/simulados is the single source. Each platform bundles its own copy, with one
flat file name per simulado, the same on all three:

  CLI      devopsherocli/exams/data/<id>.json
  Expo     devopshero-mobile/assets/data/simulados/<id>.json
  SwiftUI  devopshero-ios-swiftui/Sources/Resources/<id>.json

The copies are minified (no whitespace). tests/test_practice_exams.py fails when a
copy drifts from the source, so run `make simulados` after editing data/simulados.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "data" / "simulados"
# simulado id -> source file, in the order the apps list them
EXAMS = {
    "aws-cloud-practitioner": "aws/cloud-practitioner.json",
    "datadog-fundamentals": "datadog/fundamentals.json",
    "datadog-apm": "datadog/apm.json",
}
TARGETS = [
    ROOT / "devopsherocli" / "exams" / "data",
    ROOT / "devopshero-mobile" / "assets" / "data" / "simulados",
    ROOT / "devopshero-ios-swiftui" / "Sources" / "Resources",
]


def bundled(exam_id: str) -> str:
    """The exact text every platform copy must have."""
    data = json.loads((SOURCE / EXAMS[exam_id]).read_text(encoding="utf-8"))
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"


def main() -> int:
    for target in TARGETS:
        target.mkdir(parents=True, exist_ok=True)
        for exam_id in EXAMS:
            (target / f"{exam_id}.json").write_text(bundled(exam_id), encoding="utf-8")
            print(f"  {(target / f'{exam_id}.json').relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
