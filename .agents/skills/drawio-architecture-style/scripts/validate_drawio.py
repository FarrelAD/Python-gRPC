"""Validate Draw.io XML files against the repository's architecture diagram style rules."""

from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def validate_drawio(path: Path) -> list[str]:
    """Return a list of style/geometry violations found in a .drawio file."""
    errors: list[str] = []
    tree = ET.parse(path)
    root = tree.getroot()
    model = root.find(".//mxGraphModel")
    if model is None:
        return ["Missing <mxGraphModel> element."]

    pw = int(model.attrib.get("pageWidth", 0))
    ph = int(model.attrib.get("pageHeight", 0))

    for cell in root.findall(".//mxCell"):
        cid = cell.attrib.get("id", "<unknown>")
        style = cell.attrib.get("style", "")
        geom = cell.find("mxGeometry")

        if geom is not None and "x" in geom.attrib and "width" in geom.attrib:
            x = float(geom.attrib["x"])
            y = float(geom.attrib["y"])
            w = float(geom.attrib["width"])
            h = float(geom.attrib["height"])

            if w <= 1 or h <= 1:
                errors.append(f"Cell '{cid}' has tiny/orphaned dimensions ({w}x{h}).")
            if x + w > pw or y + h > ph:
                errors.append(
                    f"Cell '{cid}' overflows page bounds ({x + w}x{y + h} > {pw}x{ph})."
                )
            if (cid.endswith("_badge") or cid == "gw_b1") and h != 24:
                errors.append(f"Badge '{cid}' height is {h} (expected 24).")

        if cell.attrib.get("edge") == "1":
            for req in ("fontSize=11", "fontStyle=1", "exitX=", "entryX=", "labelBackgroundColor=#FFFFFF"):
                if req not in style:
                    errors.append(f"Edge '{cid}' is missing required style '{req}'.")

    return errors


def main() -> int:
    """CLI entry point for validating one or more .drawio files."""
    if len(sys.argv) < 2:
        print("Usage: python validate_drawio.py <path-to-diagram.drawio>", file=sys.stderr)
        return 2

    exit_code = 0
    for arg in sys.argv[1:]:
        target = Path(arg)
        issues = validate_drawio(target)
        if issues:
            exit_code = 1
            print(f"FAIL: {target}")
            for issue in issues:
                print(f"  - {issue}")
        else:
            print(f"OK: {target} passed all drawio-architecture-style checks.")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
