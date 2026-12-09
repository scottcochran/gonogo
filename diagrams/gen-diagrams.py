#!/usr/bin/env python3
"""Generate the langchain-cloud diagrams (SVG, adaptive light and dark).

Each diagram is a module diagrams/src/d_<id>_<slug>.py exposing ID, SLUG and build() -> Canvas. Output:
diagrams/<ID>-<SLUG>-<DATE>.svg. Run with no arguments for all, or with ids (for example A1). Every output is
parsed as XML before it is written; overlap warnings are printed under its path.

The method is the TOPAK diagram family's (../TOPAK/diagrams). No dependencies beyond the standard library. Run it
under the pinned interpreter, or coordinates may move (Python 3.12 changed float sum()):
  uv run --no-project --python 3.9 python diagrams/gen-diagrams.py [IDS]
"""
import importlib
import pathlib
import sys
import xml.etree.ElementTree as ET

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "src"))

from lib import DATE  # noqa: E402


def main(argv):
    want = {a.upper() for a in argv}
    failed = 0
    for name in sorted(p.stem for p in (HERE / "src").glob("d_*.py")):
        if want and name.split("_")[1].upper() not in want:
            continue
        try:
            m = importlib.import_module(name)
            canvas = m.build()
            svg = canvas.svg()
            ET.fromstring(svg)
        except Exception as e:  # report and carry on, so one broken module cannot block the rest
            print(f"ERROR {name}: {e!r}")
            failed += 1
            continue
        out = HERE / f"{m.ID}-{m.SLUG}-{DATE}.svg"
        out.write_text(svg, encoding="utf-8")
        print(out.relative_to(HERE.parent))
        for w in canvas.warnings:
            print("  WARNING", w)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
