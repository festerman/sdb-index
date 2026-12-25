#!/usr/bin/env python3
"""Export the trusted index and prepare a masked pilot provenance review."""

import argparse
import csv
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from baseline import INDEX, ROOT, fingerprint, write_json


TABLE = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
TEXT = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
NS = {"table": TABLE, "text": TEXT}
SHEET = "Mall 1700-talet"
COLUMNS = tuple(chr(65 + i) for i in range(26))
TARGETS = tuple(column for column in COLUMNS if column not in ("U", "V", "W"))
ADMINISTRATIVE = {"A", "B", "C", "D", "M", "Y"}
BASELINE = ROOT / "baseline/C0020717_00011"
SEED = ROOT / "provenance/pilot-seed.json"
DECISIONS = ROOT / "provenance/review-decisions.json"
OUTPUT = ROOT / "provenance/pilot"
REVIEW_COLUMNS = [
    "record_id", "dbref", "column", "field", "raw_index_value", "source_target",
    "provenance", "evidence_lines", "review_status", "usable_for_training",
    "usable_for_evaluation", "notes",
]


def apply_reading_corrections(reviewed, decisions):
    by_order = {line["order"]: line for line in reviewed["lines"]}
    for correction in decisions["line_corrections"]:
        line = by_order.get(correction["line_order"])
        if line is None or line["line_id"] != correction["line_id"]:
            raise ValueError("Phase 2 correction refers to a missing or stale line")
        if line["verified_text"] != correction["previous_verified_text"]:
            raise ValueError("Phase 2 correction no longer matches the prior human reading")
        line["verified_text"] = correction["verified_text"]
        line["phase2_review_note"] = correction["note"]


def notice_membership(link):
    membership = set()
    for part in link["line_orders"].split(";"):
        ends = part.split("-")
        membership.update(range(int(ends[0]), int(ends[-1]) + 1))
    return membership


def text_content(element):
    result = element.text or ""
    for child in element:
        if child.tag == f"{{{TEXT}}}s":
            result += " " * int(child.get(f"{{{TEXT}}}c", "1"))
        elif child.tag == f"{{{TEXT}}}tab":
            result += "\t"
        elif child.tag == f"{{{TEXT}}}line-break":
            result += "\n"
        else:
            result += text_content(child)
        result += child.tail or ""
    return result


def read_index(path):
    with zipfile.ZipFile(path) as archive:
        root = ET.fromstring(archive.read("content.xml"))
    sheets = [
        table for table in root.findall(".//table:table", NS)
        if table.get(f"{{{TABLE}}}name") == SHEET
    ]
    if len(sheets) != 1:
        raise ValueError(f"Expected exactly one {SHEET!r} sheet")
    records, headings, excluded = [], None, {}
    row_number = 1
    for row in sheets[0].findall(".//table:table-row", NS):
        repeat = int(row.get(f"{{{TABLE}}}number-rows-repeated", "1"))
        cells = []
        for cell in row:
            if cell.tag not in (f"{{{TABLE}}}table-cell", f"{{{TABLE}}}covered-table-cell"):
                continue
            value = {
                "text": "\n".join(text_content(p) for p in cell.findall("text:p", NS)),
                "attributes": dict(cell.attrib),
            }
            cells.extend([value] * min(
                int(cell.get(f"{{{TABLE}}}number-columns-repeated", "1")),
                len(COLUMNS) - len(cells),
            ))
            if len(cells) == len(COLUMNS):
                break
        cells.extend({"text": "", "attributes": {}} for _ in range(len(COLUMNS) - len(cells)))
        raw = dict(zip(COLUMNS, cells))
        if headings is None:
            headings = {column: cell["text"] for column, cell in raw.items()}
            if headings["D"] != "DBref" or headings["Z"] != "Privat kommentar":
                raise ValueError("Unexpected index column layout")
        else:
            match = re.fullmatch(r"EI:1/(\d{4})/(\d+|-)", raw["D"]["text"])
            if match:
                year = int(match[1])
                if 1751 <= year <= 1768:
                    for offset in range(repeat):
                        records.append({
                            "record_id": f"{SHEET}:row-{row_number + offset}",
                            "source_row": row_number + offset,
                            "dbref": raw["D"]["text"],
                            "raw_cells": raw,
                        })
                else:
                    excluded[str(year)] = excluded.get(str(year), 0) + repeat
        row_number += repeat
    if not records:
        raise ValueError("No trusted-range indexed records found")
    return {"sheet": SHEET, "headings": headings, "records": records,
            "excluded_reference_years": excluded}


def prepare_fields(index, links, reviewed, seeds, geometry):
    lines = {line["order"]: line for line in reviewed["lines"]}
    fields, mappings = [], []
    seen = set()
    for link in links:
        dbref = link["dbref"]
        if dbref in seen or link["review_status"] != "confirmed":
            raise ValueError(f"Duplicate or unconfirmed pilot mapping: {dbref}")
        seen.add(dbref)
        matches = [
            record for record in index["records"]
            if record["dbref"] == dbref
            and record["raw_cells"]["C"]["text"] == link["index_sort_key"]
        ]
        if len(matches) != 1:
            raise ValueError(f"Ambiguous index row for {dbref}")
        record = matches[0]
        mappings.append({"record_id": record["record_id"], **link})
        membership = notice_membership(link)
        if dbref not in seeds:
            raise ValueError(f"Missing provenance seed for {dbref}")
        if set(seeds[dbref]) - set(TARGETS):
            raise ValueError(f"Unexpected seed fields for {dbref}")
        for column in TARGETS:
            assessment = seeds[dbref].get(column, {
                "provenance": "unknown",
                "source_target": None,
                "lines": [],
                "notes": "Not yet assessed; blank index cells are not proof of absence.",
            })
            if column in ADMINISTRATIVE:
                assessment = {
                    "provenance": "administrative", "source_target": None, "lines": [],
                    "notes": "Workflow/reference field or explicitly ignored column; not a model target.",
                }
            if assessment["provenance"] not in (
                "explicit", "derived", "other-source", "unknown", "administrative"
            ):
                raise ValueError(f"Invalid provenance for {dbref} {column}")
            evidence = []
            for order in assessment["lines"]:
                if order not in membership or order not in lines or order not in geometry:
                    raise ValueError(f"Evidence line {order} is outside {dbref}")
                line = lines[order]
                if line["line_id"] != geometry[order]["id"]:
                    raise ValueError(f"Stale line ID for {dbref} line {order}")
                evidence.append({
                    "image_id": link["image_id"], "line_order": order,
                    "line_id": line["line_id"], "verified_text": line["verified_text"],
                    "polygon": geometry[order]["polygon"],
                    "baseline": geometry[order]["baseline"],
                    "text_source": line.get("phase2_review_note", "Phase 1 reviewed-lines.json"),
                })
            if assessment["provenance"] in ("explicit", "derived") and not evidence:
                raise ValueError(f"Supported field lacks evidence: {dbref} {column}")
            if assessment["provenance"] in ("explicit", "derived") and not isinstance(
                assessment["source_target"], str
            ):
                raise ValueError(f"Supported target must be a string: {dbref} {column}")
            fields.append({
                "record_id": record["record_id"], "dbref": dbref,
                "column": column, "field": index["headings"][column],
                "raw_index_value": record["raw_cells"][column]["text"],
                "source_target": assessment["source_target"],
                "provenance": assessment["provenance"],
                "subject": "primary deceased",
                "event": assessment.get("event"),
                "notice_year_context": dbref.split("/")[1],
                "evidence": evidence, "notes": assessment["notes"],
                "enrichment_facts": assessment.get("enrichment_facts", []),
                "review_status": "proposed" if column not in ADMINISTRATIVE else "not-a-target",
                "usable_for_training": False, "usable_for_evaluation": False,
            })
    if set(seeds) != seen:
        raise ValueError("Seed and confirmed pilot notice sets differ")
    return fields, mappings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT,
                        help="New output directory; existing directories are never overwritten")
    args = parser.parse_args()
    output = (ROOT / args.output).resolve()
    reviewed_path = BASELINE / "reviewed-lines.json"
    reviewed = json.loads(reviewed_path.read_text())
    if reviewed["source_review"] != fingerprint(BASELINE / "review.html"):
        raise ValueError("Reviewed HTML changed; import its latest human readings first")
    index = read_index(INDEX)
    with (BASELINE / "notice-review.csv").open(newline="") as source:
        links = list(csv.DictReader(source))
    seeds = json.loads(SEED.read_text())
    geometry = {line["order"]: line for line in json.loads((BASELINE / "lines.json").read_text())}
    decisions = json.loads(DECISIONS.read_text())
    apply_reading_corrections(reviewed, decisions)
    fields, mappings = prepare_fields(index, links, reviewed, seeds, geometry)
    sources = [fingerprint(path) for path in (
        INDEX, reviewed_path, BASELINE / "notice-review.csv",
        BASELINE / "lines.json", SEED, DECISIONS,
    )]
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "raw-index.json", index)
    write_json(output / "field-review.json", {"mappings": mappings, "fields": fields})
    columns = REVIEW_COLUMNS
    with (output / "field-review.csv").open("w", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=columns)
        writer.writeheader()
        for field in fields:
            writer.writerow({
                **{column: field[column] for column in columns if column != "evidence_lines"},
                "evidence_lines": ";".join(str(e["line_order"]) for e in field["evidence"]),
            })
    counts = {name: sum(f["provenance"] == name for f in fields) for name in (
        "explicit", "derived", "other-source", "unknown", "administrative"
    )}
    write_json(output / "manifest.json", {
        "status": "awaiting-field-review", "sources": sources,
        "trusted_index_rows": len(index["records"]), "pilot_notice_count": len(mappings),
        "pilot_field_count": len(fields), "provenance_counts": counts,
        "all_training_and_evaluation_masks": False,
        "source_targets_are": "proposals for structured indexing, not line-recognition transcripts",
        "confirmed_policies": decisions["policies"],
    })
    print(f"Preserved {len(index['records'])} index rows; prepared {len(fields)} masked field assessments")
    print(f"Review: {output / 'field-review.csv'}")


if __name__ == "__main__":
    main()
