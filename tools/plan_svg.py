"""Create an AxiDraw Plob on a capable computer for lightweight Pi plotting."""

import argparse
import hashlib
import re
from pathlib import Path

from lxml import etree
from pyaxidraw import axidraw

ESTIMATE_KEYS = (
    "estimated_total_seconds",
    "distance_pendown_m",
    "distance_total_m",
    "pen_lifts",
)


def parse_dim_to_mm(value: str) -> float | None:
    match = re.fullmatch(r"\s*([\d.eE+\-]+)\s*(mm|cm|in|px)?\s*", value, re.I)
    if not match:
        return None
    number = float(match.group(1))
    return number * {"mm": 1.0, "cm": 10.0, "in": 25.4, "px": 25.4 / 96}[
        (match.group(2) or "px").lower()
    ]


def run_axidraw(source: Path, model: int, digest: int, preview: bool = False):
    ad = axidraw.AxiDraw()
    ad.plot_setup(str(source))
    ad.options.mode = "plot"
    ad.options.model = model
    ad.options.digest = digest
    ad.options.preview = preview
    output = ad.plot_run(output=True)
    return ad, output


def plan(source: Path, output: Path, model: int) -> None:
    source_root = etree.parse(str(source)).getroot()
    source_width = source_root.get("width", "")
    source_height = source_root.get("height", "")
    source_width_mm = parse_dim_to_mm(source_width)
    source_height_mm = parse_dim_to_mm(source_height)
    print(f"Planning {source.name} for AxiDraw model {model}...")
    _, plob_text = run_axidraw(source, model, digest=2)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(plob_text, encoding="utf-8")

    print("Calculating plot-time and distance estimates...")
    preview, _ = run_axidraw(temporary, model, digest=0, preview=True)
    values = {
        "estimated_total_seconds": preview.time_estimate,
        "distance_pendown_m": preview.distance_pendown,
        "distance_total_m": preview.distance_total,
        "pen_lifts": preview.pen_lifts,
    }

    tree = etree.parse(str(temporary))
    root = tree.getroot()
    metadata = root.find("{http://www.w3.org/2000/svg}metadata")
    if metadata is None:
        metadata = etree.SubElement(root, "metadata")
    for key in ESTIMATE_KEYS:
        metadata.set(f"plotterhub_{key}", str(values[key]))
    if source_width_mm and source_height_mm:
        output_width_mm = parse_dim_to_mm(root.get("width", ""))
        output_height_mm = parse_dim_to_mm(root.get("height", ""))
        auto_rotated = (
            output_width_mm is not None and output_height_mm is not None
            and abs(output_width_mm - source_height_mm) < 0.1
            and abs(output_height_mm - source_width_mm) < 0.1
        )
        metadata.set("plotterhub_source_width", source_width)
        metadata.set("plotterhub_source_height", source_height)
        metadata.set("plotterhub_source_width_mm", str(source_width_mm))
        metadata.set("plotterhub_source_height_mm", str(source_height_mm))
        metadata.set("plotterhub_auto_rotated", str(auto_rotated).lower())
    with source.open("rb") as source_file:
        metadata.set("plotterhub_source_sha256", hashlib.file_digest(source_file, "sha256").hexdigest())
    tree.write(str(temporary), encoding="utf-8", xml_declaration=True)
    temporary.replace(output)

    minutes = values["estimated_total_seconds"] / 60
    print(f"Wrote {output} ({output.stat().st_size / 1_000_000:.1f} MB)")
    print(f"Estimate: {minutes:.1f} min, {values['pen_lifts']} pen lifts")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", type=int, default=2)
    args = parser.parse_args()
    plan(args.source.resolve(), args.output.resolve(), args.model)


if __name__ == "__main__":
    main()
