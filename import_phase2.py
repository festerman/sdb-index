#!/usr/bin/env python3
"""Validate the reviewed field CSV and save approvals without overwriting it."""

import argparse
import copy
import csv
import json
from collections import Counter
from pathlib import Path

from baseline import ROOT, fingerprint, write_json
from phase2 import (
    ADMINISTRATIVE, BASELINE, DECISIONS, REVIEW_COLUMNS,
    apply_reading_corrections, notice_membership,
)


IMPORT_DECISIONS = ROOT / "provenance/import-decisions.json"


def import_fields(rows, proposals, mappings, lines, geometry, decisions):
    expected = {(field["record_id"], field["column"]): field for field in proposals}
    if len(expected) != len(proposals):
        raise ValueError("Duplicate proposed field identifiers")
    notices = {mapping["record_id"]: mapping for mapping in mappings}
    seen, imported = set(), []
    for row in rows:
        if set(row) != set(REVIEW_COLUMNS) or any(value is None for value in row.values()):
            raise ValueError("Malformed CSV row or missing/extra columns")
        key = row["record_id"], row["column"]
        if key in seen or key not in expected:
            raise ValueError(f"Duplicate or unexpected reviewed field: {key}")
        seen.add(key)
        original = expected[key]
        for name in ("record_id", "dbref", "column", "field", "raw_index_value"):
            if row[name] != original[name]:
                raise ValueError(f"Immutable {name} changed for {key}")
        for name in ("usable_for_training", "usable_for_evaluation"):
            if row[name].strip().lower() != "false":
                raise ValueError(f"Reviewed CSV must not enable {name}: {key}")
        status = row["review_status"].strip().lower()
        if status == "accepted":
            status = "approved"
        if status not in ("approved", "rejected", "proposed", "not-a-target"):
            raise ValueError(f"Unknown review status for {key}: {status}")
        provenance = row["provenance"]
        if provenance not in ("explicit", "derived", "other-source", "unknown", "administrative"):
            raise ValueError(f"Unknown provenance for {key}: {provenance}")
        if row["column"] in ADMINISTRATIVE and (
            status != "not-a-target" or provenance != "administrative"
        ):
            raise ValueError(f"Administrative field cannot become a target: {key}")
        if row["column"] not in ADMINISTRATIVE and provenance == "administrative":
            raise ValueError(f"Unexpected administrative provenance: {key}")
        notice = notices[row["record_id"]]
        membership = notice_membership(notice)
        orders = [int(part) for part in row["evidence_lines"].split(";") if part]
        if len(set(orders)) != len(orders):
            raise ValueError(f"Duplicate evidence line for {key}")
        evidence = []
        for order in orders:
            if order not in membership or order not in lines or order not in geometry:
                raise ValueError(f"Evidence line outside the notice for {key}: {order}")
            line = lines[order]
            if line["line_id"] != geometry[order]["id"]:
                raise ValueError(f"Stale evidence geometry for {key}")
            evidence.append({
                "image_id": notice["image_id"], "line_order": order,
                "line_id": line["line_id"], "verified_text": line["verified_text"],
                "polygon": geometry[order]["polygon"], "baseline": geometry[order]["baseline"],
                "text_source": line.get("phase2_review_note", "Phase 1 reviewed-lines.json"),
            })
        value = row["source_target"]
        if not value and original["source_target"] is None:
            value = None
        field = copy.deepcopy(original)
        field.update(
            source_target=value, provenance=provenance, evidence=evidence,
            notes=row["notes"], review_status=status, csv_review_status=row["review_status"],
            usable_for_training=False, usable_for_evaluation=False,
            value_status="unknown" if value is None else "stated",
        )
        age = decisions["missing_age_components"]
        if (
            status == "approved" and provenance == "unknown"
            and row["column"] in age["columns"] and not row["source_target"]
        ):
            if (notice["review_status"] != "confirmed"
                    or notice["continues_from"] != "none" or notice["continues_to"] != "none"):
                raise ValueError(f"Age absence lacks a complete reviewed notice: {key}")
            field.update(
                source_target="", provenance="not-stated", value_status="not-stated",
                age_arithmetic_default=age["arithmetic_default"],
                absence_evidence={
                    "image_id": notice["image_id"], "dbref": notice["dbref"],
                    "line_orders": notice["line_orders"], "review_status": "user-confirmed",
                },
            )
        if row["column"] == "T" and row["dbref"] in decisions["birth_parishes"]:
            field["external_provenance"] = decisions["birth_parishes"][row["dbref"]]
            field["value_status"] = "external-only"
        if status == "approved" and field["provenance"] in ("explicit", "derived"):
            if not evidence or value is None:
                raise ValueError(f"Approved supported field lacks a target or evidence: {key}")
            field["usable_for_training"] = field["usable_for_evaluation"] = True
        if status == "approved" and field["provenance"] == "not-stated":
            field["usable_for_training"] = field["usable_for_evaluation"] = True
        if "external_provenance" in field:
            field["usable_for_training"] = field["usable_for_evaluation"] = False
        suggestion = decisions["rejected_field_suggestions"].get(f"{row['dbref']}:{row['column']}")
        if suggestion and status == "rejected":
            field["unapproved_replacement"] = suggestion
        imported.append(field)
    if seen != set(expected):
        raise ValueError("Reviewed CSV omits proposed fields")
    return imported


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path,
                        default=ROOT / "provenance/pilot-reviewed")
    args = parser.parse_args()
    directory = args.directory.resolve()
    output = directory / "approved-fields.json"
    status_path = directory / "approval-status.json"
    for path in (output, status_path):
        if path.exists():
            raise FileExistsError(f"Will not overwrite existing approvals: {path}")
    manifest = json.loads((directory / "manifest.json").read_text())
    for source in manifest["sources"]:
        if fingerprint(Path(source["path"])) != source:
            raise ValueError(f"Proposal source changed: {source['path']}")
    proposals = json.loads((directory / "field-review.json").read_text())
    csv_path = directory / "field-review.csv"
    with csv_path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != REVIEW_COLUMNS:
            raise ValueError("Reviewed CSV header differs from the exported template")
        rows = list(reader)
    reviewed = json.loads((BASELINE / "reviewed-lines.json").read_text())
    if reviewed["source_review"] != fingerprint(BASELINE / "review.html"):
        raise ValueError("Reviewed HTML changed; import its latest human readings first")
    apply_reading_corrections(reviewed, json.loads(DECISIONS.read_text()))
    lines = {line["order"]: line for line in reviewed["lines"]}
    geometry = {line["order"]: line for line in json.loads((BASELINE / "lines.json").read_text())}
    decisions = json.loads(IMPORT_DECISIONS.read_text())
    fields = import_fields(rows, proposals["fields"], proposals["mappings"], lines, geometry, decisions)
    write_json(output, {"mappings": proposals["mappings"], "fields": fields,
                       "reviewed_csv": fingerprint(csv_path),
                       "proposal": fingerprint(directory / "field-review.json"),
                       "proposal_manifest": fingerprint(directory / "manifest.json"),
                       "importer": fingerprint(Path(__file__).resolve()),
                       "import_decisions": fingerprint(IMPORT_DECISIONS),
                       "target_kind": "structured indexing, not recognition line transcripts"})
    summary = {
        "review_status_counts": dict(Counter(field["review_status"] for field in fields)),
        "usable_field_count": sum(field["usable_for_training"] for field in fields),
        "usable_not_stated_age_count": sum(
            field["usable_for_training"] and field["value_status"] == "not-stated"
            for field in fields
        ),
        "approved_but_masked": [
            {"dbref": field["dbref"], "column": field["column"],
             "provenance": field["provenance"], "value_status": field["value_status"]}
            for field in fields if field["review_status"] == "approved"
            and not field["usable_for_training"]
        ],
        "pending": [{"dbref": field["dbref"], "column": field["column"]}
                    for field in fields if field["review_status"] == "proposed"],
        "rejected": [{"dbref": field["dbref"], "column": field["column"], "notes": field["notes"]}
                     for field in fields if field["review_status"] == "rejected"],
        "evaluation_note": "Report populated fields and reviewed absences separately; never score unknowns or let sparse blanks dominate accuracy.",
        "recognition_training_started": False,
    }
    write_json(status_path, summary)
    print(f"Imported {len(fields)} fields; {summary['usable_field_count']} usable structured targets")
    print(f"Status: {status_path}")


if __name__ == "__main__":
    main()
