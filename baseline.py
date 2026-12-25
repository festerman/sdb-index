#!/usr/bin/env python3
"""Generate an unchanged-model PAGE XML baseline and a local review page."""

import argparse
import hashlib
import html
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from importlib import metadata, resources
from pathlib import Path


ROOT = Path(__file__).resolve().parent
MODEL = ROOT / ".models/swedish-lion-kraken-ppocrv6-medium-handwritten.safetensors"
INDEX = ROOT / "indexed/U-Tärna 1751-1799_enhanced.ods"


def fingerprint(path):
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": digest}


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def prepare_review(xml_path, image, output):
    root = ET.parse(xml_path).getroot()
    namespace = {"p": root.tag.split("}")[0][1:]}
    page = root.find("p:Page", namespace)
    if page is None:
        raise ValueError("Baseline output has no PAGE Page element")
    width, height = int(page.attrib["imageWidth"]), int(page.attrib["imageHeight"])
    lines = []
    for number, line in enumerate(page.findall(".//p:TextLine", namespace), 1):
        coords = line.find("p:Coords", namespace)
        baseline = line.find("p:Baseline", namespace)
        text = line.find("p:TextEquiv/p:Unicode", namespace)
        if coords is None or baseline is None:
            raise ValueError(f"Line {number} lacks coordinates or baseline")
        recognized_text = text.text if text is not None and text.text else ""
        lines.append({
            "order": number,
            "id": line.attrib["id"],
            "polygon": coords.attrib["points"],
            "baseline": baseline.attrib["points"],
            "text": recognized_text,
            "recognition_status": "recognized" if recognized_text else "empty",
            "review_status": "unreviewed",
        })
    if not lines:
        raise ValueError("Baseline output contains no recognized lines")
    if not any(line["text"] for line in lines):
        raise ValueError("All baseline lines have empty recognition")
    annotations = {}
    annotation_path = output / "annotations.json"
    if annotation_path.exists():
        review_data = json.loads(annotation_path.read_text())
        if review_data["image_id"] != image.stem:
            raise ValueError("Human annotations refer to a different image")
        by_order = {line["order"]: line["id"] for line in lines}
        for annotation in review_data["annotations"]:
            order = annotation["line_order"]
            if order in annotations or by_order.get(order) != annotation["line_id"]:
                raise ValueError(f"Duplicate or mismatched human annotation for line {order}")
            if by_order.get(annotation["related_line_order"]) != annotation["related_line_id"]:
                raise ValueError(f"Human annotation for line {order} has a mismatched related line")
            annotations[order] = annotation
    write_json(output / "lines.json", lines)

    overlays = []
    rows = []
    for line in lines:
        number = line["order"]
        color = "#0066cc" if number % 2 else "#bb3300"
        x, y = line["baseline"].split()[0].split(",")
        annotation = annotations.get(number)
        review_text = "Unreviewed"
        if annotation:
            review_text = html.escape(annotation["note"])
            if "verified_text" in annotation:
                review_text = (
                    f'<strong>Verified text: {html.escape(annotation["verified_text"])}</strong><br>'
                    + review_text
                )
        overlays.append(
            f'<a href="#line-{number}"><polygon points="{line["polygon"]}" '
            f'fill="{color}" fill-opacity=".08" stroke="{color}" stroke-width="3"/>'
            f'<text x="{x}" y="{y}" fill="{color}" font-size="38">'
            f'{number}</text></a>'
        )
        rows.append(
            f'<tr id="line-{number}"><td>{number}</td>'
            f'<td>{html.escape(line["text"]) if line["text"] else "<em>Empty recognition: inspect this region</em>"}</td>'
            f'<td>{review_text}</td></tr>'
        )
    title = html.escape(image.stem)
    image_url = html.escape(f"../../images/{image.name}", quote=True)
    review = f"""<!doctype html>
<html lang="en"><meta charset="utf-8">
<title>Baseline review: {title}</title>
<style>
body {{ font: 16px sans-serif; margin: 1rem; }}
.review {{ display: grid; grid-template-columns: 65% 35%; align-items: start; }}
svg {{ width: 100%; position: sticky; top: 0; }}
table {{ border-collapse: collapse; width: 100%; }}
td {{ padding: .4rem; border-bottom: 1px solid #ccc; }}
tr:target {{ background: #fff0a0; }}
</style>
<h1>{title}: baseline review</h1>
<p>Uncorrected machine recognition, not training ground truth.
Numbers show serialized line order. Click a polygon to highlight its text row.
Check column order, missed lines, notice starts/ends and continuations.
Human annotations are shown separately; the baseline text and geometry are unchanged.</p>
<div class="review">
<svg viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">
<image href="{image_url}" width="{width}" height="{height}"/>
{"".join(overlays)}
</svg>
<table><thead><tr><th>Order</th><th>Machine text</th><th>Human review</th></tr></thead>
<tbody>{"".join(rows)}</tbody></table>
</div></html>
"""
    (output / "review.html").write_text(review)
    return len(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", nargs="?", default="C0020717_00011.jpg",
                        help="Filename of an image in images/ (default: pilot image 11)")
    args = parser.parse_args()
    if Path(args.image).name != args.image:
        parser.error("Use a filename in images/, not a path")
    image = ROOT / "images" / args.image
    segment_model = Path(str(resources.files("kraken").joinpath("blla.mlmodel")))
    assets = [MODEL, INDEX, segment_model, *sorted((ROOT / "images").glob("*.jpg"))]
    if image not in assets:
        raise FileNotFoundError(image)
    sources = [fingerprint(path) for path in assets]
    output = ROOT / "baseline" / image.stem
    output.mkdir(parents=True, exist_ok=False)
    xml_path = output / f"{image.stem}.xml"
    command = [
        str(Path(sys.executable).parent / "kraken"),
        "-r", "-d", "cpu", "--threads", "1", "-x",
        "-i", str(image), str(xml_path),
        "segment", "-bl", "-i", str(segment_model),
        "ocr", "-m", str(MODEL), "-B", "32",
    ]
    manifest = {
        "status": "running",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "python": sys.version,
        "packages": {name: metadata.version(name) for name in ("kraken", "torch")},
        "image": image.name,
        "command": command,
        "sources": sources,
        "ground_truth": False,
    }
    manifest_path = output / "manifest.json"
    write_json(manifest_path, manifest)
    try:
        with (output / "run.log").open("w") as log:
            subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True)
    except subprocess.CalledProcessError as error:
        manifest.update(status="failed", returncode=error.returncode)
        write_json(manifest_path, manifest)
        print(f"Baseline failed; see {output / 'run.log'}", file=sys.stderr)
        raise
    try:
        manifest["line_count"] = prepare_review(xml_path, image, output)
    except (ET.ParseError, ValueError, KeyError) as error:
        manifest.update(status="invalid-output", error=str(error))
        write_json(manifest_path, manifest)
        raise
    if sources != [fingerprint(path) for path in assets]:
        manifest["status"] = "source-changed"
        write_json(manifest_path, manifest)
        raise RuntimeError("Source assets changed during the baseline run")
    manifest.update(status="complete", completed_at=datetime.now(timezone.utc).isoformat())
    write_json(manifest_path, manifest)
    print(f"Verified {manifest['line_count']} lines; review: {output / 'review.html'}")


if __name__ == "__main__":
    main()
