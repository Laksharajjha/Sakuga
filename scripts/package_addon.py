#!/usr/bin/env python3
"""Zip blender_addon/ into dist/sakuga_addon.zip (top-level folder: sakuga_addon/)."""
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "blender_addon"
OUT = ROOT / "dist" / "sakuga_addon.zip"


def main() -> None:
    OUT.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(SRC.rglob("*.py")):
            z.write(p, Path("sakuga_addon") / p.relative_to(SRC))
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
