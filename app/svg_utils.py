import re
from math import hypot

from lxml import etree
from pathlib import Path

SVG_NS = "http://www.w3.org/2000/svg"
INKSCAPE_NS = "http://www.inkscape.org/namespaces/inkscape"
NS = {"svg": SVG_NS, "inkscape": INKSCAPE_NS}

LAYER_TAG = f"{{{SVG_NS}}}g"
GROUPMODE_ATTR = f"{{{INKSCAPE_NS}}}groupmode"
LABEL_ATTR = f"{{{INKSCAPE_NS}}}label"
PLOB_ESTIMATE_KEYS = {
    "estimated_total_seconds": float,
    "distance_pendown_m": float,
    "distance_total_m": float,
    "pen_lifts": int,
}


def parse_dim_to_mm(s: str) -> float | None:
    """Parse an SVG length attribute into millimetres. Accepts mm, cm, in, px (or unitless = px)."""
    if not s:
        return None
    m = re.match(r"^\s*([\d.eE+\-]+)\s*([a-zA-Z%]*)\s*$", s)
    if not m:
        return None
    value = float(m.group(1))
    unit = (m.group(2) or "px").lower()
    if unit == "mm":
        return value
    if unit == "cm":
        return value * 10.0
    if unit == "in":
        return value * 25.4
    if unit == "px" or unit == "":
        return value * 25.4 / 96.0
    return None


def set_plob_resume_distance(path: Path, target_mm: float) -> float:
    """Set a paused PLOB's pen-down resume distance and return the old value."""
    data = path.read_bytes()
    pattern = re.compile(rb'(<plotdata\b[^>]*\bpause_dist=")(-?\d+)(")')
    match = pattern.search(data)
    if match is None:
        raise ValueError("No resume data")
    old_mm = int(match.group(2)) / 1000.0
    target_um = round(max(0.0, target_mm) * 1000)
    updated = data[:match.start(2)] + str(target_um).encode() + data[match.end(2):]
    temp = path.with_name(f"{path.name}.tmp")
    temp.write_bytes(updated)
    temp.replace(path)
    return old_mm


def plob_resume_target_for_paper_y(path: Path, target_y_mm: float,
                                   paper_height_mm: float,
                                   auto_rotated: bool) -> dict:
    """Map a paper Y position to pen-down travel in a top-to-bottom PLOB."""
    root = etree.parse(str(path)).getroot()
    cumulative_mm = 0.0
    bands = []
    max_band_span = max(2.0, paper_height_mm * 0.01)

    for index, node in enumerate(root.xpath(".//svg:polyline", namespaces=NS)):
        points = [tuple(map(float, pair.split(",")))
                  for pair in node.get("points", "").split()]
        if len(points) < 2:
            continue
        length_mm = sum(hypot(x2 - x1, y2 - y1)
                        for (x1, y1), (x2, y2) in zip(points, points[1:])) * 25.4
        paper_y = [(x if auto_rotated else y) * 25.4 for x, y in points]
        if max(paper_y) - min(paper_y) <= max_band_span:
            bands.append((index, (min(paper_y) + max(paper_y)) / 2, cumulative_mm))
        cumulative_mm += length_mm

    if len(bands) < 20:
        raise ValueError("This preplanned plot is not ordered from top to bottom")

    # Planning may place page-wide guides before the dense top-to-bottom run.
    # The start of the run is the last large reset back toward the page top.
    start = 0
    largest_drop = 0.0
    for pos in range(1, len(bands)):
        drop = bands[pos][1] - bands[pos - 1][1]
        if drop < largest_drop:
            largest_drop = drop
            start = pos
    if largest_drop > -paper_height_mm * 0.20:
        start = 0

    ordered = bands[start:]
    centers = [item[1] for item in ordered]
    forward_steps = sum(b + max_band_span >= a for a, b in zip(centers, centers[1:]))
    if (max(centers) - min(centers) < paper_height_mm * 0.20
            or forward_steps / max(1, len(centers) - 1) < 0.90):
        raise ValueError("This preplanned plot is not ordered from top to bottom")

    requested = max(0.0, min(paper_height_mm, target_y_mm))
    _, snapped_y, distance_mm = min(ordered, key=lambda item: abs(item[1] - requested))
    return {"paper_y_mm": snapped_y, "pendown_mm": distance_mm}


def _top_level_layers(root):
    return [g for g in root if g.tag == LAYER_TAG and g.get(GROUPMODE_ATTR) == "layer"]


def plob_info(root, model: int | None = None) -> dict:
    """Return validated AxiDraw Plob metadata, or ``{"is_plob": False}``."""
    nodes = root.xpath("//*[self::svg:plotdata|self::plotdata]", namespaces=NS)
    if not nodes:
        return {"is_plob": False}
    plotdata = nodes[0]
    plob_model = plotdata.get("model")
    plob_version = plotdata.get("plob_version")
    if not plob_model or not plob_version:
        return {"is_plob": False}

    try:
        from axidrawinternal import digest_svg
        valid = digest_svg.verify_plob(root, model or int(plob_model))
    except (ImportError, TypeError, ValueError):
        valid = False
    if not valid:
        return {"is_plob": False}

    estimate = {}
    metadata = root.find(f"{{{SVG_NS}}}metadata")
    if metadata is None:
        metadata = root.find("metadata")
    if metadata is not None:
        for key, cast in PLOB_ESTIMATE_KEYS.items():
            value = metadata.get(f"plotterhub_{key}")
            if value is not None:
                try:
                    estimate[key] = cast(float(value)) if cast is int else cast(value)
                except ValueError:
                    pass
    source = {}
    if metadata is not None:
        for key in ("source_width", "source_height"):
            value = metadata.get(f"plotterhub_{key}")
            if value:
                source[f"plob_{key}"] = value
        for key in ("source_width_mm", "source_height_mm"):
            value = metadata.get(f"plotterhub_{key}")
            if value:
                try:
                    source[f"plob_{key}"] = float(value)
                except ValueError:
                    pass
        source["plob_auto_rotated"] = (
            metadata.get("plotterhub_auto_rotated", "false").lower() == "true"
        )
    return {
        "is_plob": True,
        "plob_model": int(plob_model),
        "plob_version": plob_version,
        "plob_estimate": estimate or None,
        **source,
    }


def read_plob_info(svg_path: Path, model: int | None = None) -> dict:
    tree = etree.parse(str(svg_path))
    return plob_info(tree.getroot(), model)


def parse_layers(svg_path: Path) -> dict:
    tree = etree.parse(str(svg_path))
    root = tree.getroot()
    digest = plob_info(root)
    layers = []
    for i, g in enumerate(_top_level_layers(root)):
        label = g.get(LABEL_ATTR) or f"Layer {i + 1}"
        if digest["is_plob"] and label == "__digest-root__":
            label = "Preplanned plot"
        layers.append(
            {
                "index": i,
                "label": label,
                "addressable": bool(label) and label[0].isdigit(),
            }
        )
    # Ordinary SVGs do not have Inkscape's layer metadata. Treat the complete
    # document as one virtual layer so they remain valid plotting inputs.
    if not layers:
        layers.append({"index": 0, "label": "Plot", "addressable": False})
    return {
        "layers": layers,
        "width": root.get("width", ""),
        "height": root.get("height", ""),
        "viewBox": root.get("viewBox", ""),
        "width_mm": parse_dim_to_mm(root.get("width", "")),
        "height_mm": parse_dim_to_mm(root.get("height", "")),
        **digest,
    }


def filter_to_layers(svg_path: Path, keep_indices: list[int], out_path: Path) -> None:
    tree = etree.parse(str(svg_path))
    root = tree.getroot()
    keep = set(keep_indices)
    layers = _top_level_layers(root)
    if not layers:
        if 0 not in keep:
            raise ValueError("The virtual Plot layer must be selected")
        tree.write(str(out_path), xml_declaration=True, encoding="utf-8")
        return
    for i, g in enumerate(layers):
        if i not in keep:
            g.getparent().remove(g)
    tree.write(str(out_path), xml_declaration=True, encoding="utf-8")


def transform_to_paper(
    svg_path: Path,
    out_path: Path,
    paper_width_mm: float,
    paper_height_mm: float,
    margin_top_mm: float,
    margin_right_mm: float,
    margin_bottom_mm: float,
    margin_left_mm: float,
    fit_content: bool,
    transform_scale: float = 1.0,
    transform_rotation_deg: float = 0.0,
    transform_offset_x_mm: float = 0.0,
    transform_offset_y_mm: float = 0.0,
) -> None:
    """Write a new SVG sized to the paper, with the source SVG's content wrapped in
    a <g transform="..."> that centers it within the margin box, optionally scales
    it to fit, and applies the user's scale/rotation/offset around the content center.

    The output SVG uses mm as its user-unit coordinate space (viewBox = 0 0 paper_w paper_h)
    so pyaxidraw renders it 1:1 on the plotter bed.
    """
    tree = etree.parse(str(svg_path))
    root = tree.getroot()

    orig_w_mm = parse_dim_to_mm(root.get("width", "")) or paper_width_mm
    orig_h_mm = parse_dim_to_mm(root.get("height", "")) or paper_height_mm

    vb = root.get("viewBox", "")
    if vb:
        parts = vb.split()
        vb_x, vb_y, vb_w, vb_h = (float(p) for p in parts[:4])
    else:
        vb_x, vb_y = 0.0, 0.0
        vb_w, vb_h = orig_w_mm, orig_h_mm

    available_w = max(0.0, paper_width_mm - margin_left_mm - margin_right_mm)
    available_h = max(0.0, paper_height_mm - margin_top_mm - margin_bottom_mm)

    if fit_content and orig_w_mm > 0 and orig_h_mm > 0 and available_w > 0 and available_h > 0:
        fit_scale = min(available_w / orig_w_mm, available_h / orig_h_mm)
    else:
        fit_scale = 1.0

    total_mm_scale = fit_scale * transform_scale
    # Source user units -> paper mm.
    user_scale = total_mm_scale * (orig_w_mm / vb_w) if vb_w else total_mm_scale

    # Rotate/scale the content around its own center; that center lands at
    # (center_x_mm, center_y_mm) on the paper (the middle of the available area,
    # shifted by the user's offset).
    center_x_mm = margin_left_mm + available_w / 2 + transform_offset_x_mm
    center_y_mm = margin_top_mm + available_h / 2 + transform_offset_y_mm
    vb_center_x = vb_x + vb_w / 2
    vb_center_y = vb_y + vb_h / 2

    nsmap = {k: v for k, v in root.nsmap.items() if k}
    nsmap[None] = SVG_NS
    new_root = etree.Element(f"{{{SVG_NS}}}svg", nsmap=nsmap)
    new_root.set("width", f"{paper_width_mm}mm")
    new_root.set("height", f"{paper_height_mm}mm")
    new_root.set("viewBox", f"0 0 {paper_width_mm} {paper_height_mm}")

    group = etree.SubElement(new_root, f"{{{SVG_NS}}}g")
    group.set(
        "transform",
        f"translate({center_x_mm},{center_y_mm}) "
        f"rotate({transform_rotation_deg}) "
        f"scale({user_scale}) "
        f"translate({-vb_center_x},{-vb_center_y})",
    )
    for child in list(root):
        group.append(child)

    etree.ElementTree(new_root).write(str(out_path), xml_declaration=True, encoding="utf-8")
