import tempfile
import unittest
import zipfile
from pathlib import Path

from import_phase2 import import_fields
from phase2 import COLUMNS, REVIEW_COLUMNS, SHEET, prepare_fields, read_index


class ProvenanceTests(unittest.TestCase):
    def test_index_preserves_repeated_records_and_text_without_expanding_blank_rows(self):
        headings = [f"<table:table-cell><text:p>{column}</text:p></table:table-cell>"
                    for column in COLUMNS]
        headings[3] = "<table:table-cell><text:p>DBref</text:p></table:table-cell>"
        headings[25] = "<table:table-cell><text:p>Privat kommentar</text:p></table:table-cell>"
        cells = ['<table:table-cell/>'] * 26
        cells[2] = '<table:table-cell><text:p>4</text:p></table:table-cell>'
        cells[3] = '<table:table-cell><text:p>EI:1/1751/004</text:p></table:table-cell>'
        cells[6] = (
            '<table:table-cell><text:p>Anna<text:s text:c="2"/>Maria'
            '<text:tab/>Tärna<text:line-break/>U</text:p></table:table-cell>'
        )
        body = (
            f'<table:table-row>{"".join(headings)}</table:table-row>'
            f'<table:table-row table:number-rows-repeated="2">{"".join(cells)}</table:table-row>'
            f'<table:table-row>{"".join(cells).replace("1751/004", "1769/001")}</table:table-row>'
            '<table:table-row table:number-rows-repeated="1047085"><table:table-cell/></table:table-row>'
        )
        xml = (
            '<root xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
            'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">'
            f'<table:table table:name="{SHEET}">{body}</table:table></root>'
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "index.ods"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("content.xml", xml)
            result = read_index(path)
        records = result["records"]
        self.assertEqual([r["source_row"] for r in records], [2, 3])
        self.assertNotEqual(records[0]["record_id"], records[1]["record_id"])
        self.assertEqual(records[0]["dbref"], records[1]["dbref"])
        self.assertEqual(records[0]["raw_cells"]["G"]["text"], "Anna  Maria\tTärna\nU")
        self.assertEqual(result["excluded_reference_years"], {"1769": 1})

    def inputs(self):
        dbref = "EI:1/1751/004"
        raw = {column: {"text": ""} for column in COLUMNS}
        raw["C"]["text"], raw["D"]["text"], raw["H"]["text"] = "4", dbref, "Persson"
        index = {"records": [{"record_id": "row-5", "dbref": dbref, "raw_cells": raw}],
                 "headings": {column: column for column in COLUMNS}}
        links = [{"dbref": dbref, "review_status": "confirmed", "index_sort_key": "4",
                  "line_orders": "35-40", "image_id": "C0020717_00011"}]
        reviewed = {"lines": [{"order": 35, "line_id": "line-35",
                              "verified_text": "Per Ersons son"}]}
        seeds = {dbref: {"H": {"provenance": "derived", "source_target": "Persson",
                              "lines": [35], "notes": "From named father."}}}
        geometry = {35: {"id": "line-35", "polygon": "0,0 9,0 9,9",
                         "baseline": "0,5 9,5"}}
        return index, links, reviewed, seeds, geometry

    def test_supported_proposals_remain_masked_and_blank_fields_remain_unknown(self):
        fields, _ = prepare_fields(*self.inputs())
        surname = next(field for field in fields if field["column"] == "H")
        self.assertEqual(surname["provenance"], "derived")
        self.assertEqual(surname["evidence"][0]["verified_text"], "Per Ersons son")
        self.assertTrue(all(not f["usable_for_training"] and not f["usable_for_evaluation"]
                            for f in fields))
        self.assertEqual(next(f for f in fields if f["column"] == "I")["provenance"], "unknown")

    def test_evidence_cannot_leak_from_another_notice_or_use_stale_geometry(self):
        inputs = self.inputs()
        inputs[3]["EI:1/1751/004"]["H"]["lines"] = [1]
        with self.assertRaisesRegex(ValueError, "outside"):
            prepare_fields(*inputs)
        inputs = self.inputs()
        inputs[4][35]["id"] = "different-run"
        with self.assertRaisesRegex(ValueError, "Stale"):
            prepare_fields(*inputs)

    def test_ambiguous_index_rows_are_not_silently_merged(self):
        inputs = self.inputs()
        inputs[0]["records"].append(dict(inputs[0]["records"][0], record_id="row-6"))
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            prepare_fields(*inputs)

    def approval_inputs(self):
        inputs = self.inputs()
        fields, mappings = prepare_fields(*inputs)
        mappings[0].update(continues_from="none", continues_to="none")
        rows = []
        for field in fields:
            row = {name: "" if field.get(name) is None else str(field[name])
                   for name in REVIEW_COLUMNS if name != "evidence_lines"}
            row["evidence_lines"] = ";".join(str(e["line_order"]) for e in field["evidence"])
            rows.append(row)
        decisions = {
            "missing_age_components": {"columns": ["N", "O", "P", "Q"], "arithmetic_default": "0"},
            "birth_parishes": {"EI:1/1751/004": {"usable": False, "source": "birth notice"}},
            "rejected_field_suggestions": {},
        }
        lines = {line["order"]: line for line in inputs[2]["lines"]}
        return rows, fields, mappings, lines, inputs[4], decisions

    def test_accepted_age_absence_has_a_separate_zero_default_not_a_written_zero(self):
        inputs = self.approval_inputs()
        for row in inputs[0]:
            if row["column"] in ("H", "J", "O", "T"):
                row["review_status"] = "accepted"
        result = {field["column"]: field for field in import_fields(*inputs)}
        self.assertTrue(result["H"]["usable_for_training"])
        self.assertEqual(result["O"]["source_target"], "")
        self.assertEqual(result["O"]["value_status"], "not-stated")
        self.assertEqual(result["O"]["age_arithmetic_default"], "0")
        self.assertTrue(result["O"]["usable_for_training"])
        self.assertFalse(result["T"]["usable_for_training"])
        self.assertEqual(result["T"]["value_status"], "external-only")
        self.assertFalse(result["J"]["usable_for_training"])
        self.assertFalse(result["I"]["usable_for_training"])
        inputs[2][0]["continues_to"] = "next-image"
        with self.assertRaisesRegex(ValueError, "complete reviewed notice"):
            import_fields(*inputs)

    def test_rejected_uncertain_age_and_sparse_proposals_are_not_approved_absences(self):
        inputs = self.approval_inputs()
        for row in inputs[0]:
            if row["column"] == "O":
                row["review_status"] = "rejected"
                row["source_target"] = "3"
                row["provenance"] = "derived"
            if row["column"] == "P":
                row.update(source_target="0", provenance="explicit",
                           evidence_lines="35", review_status="accepted")
            if row["column"] == "S":
                row.update(source_target="17270000", provenance="other-source",
                           review_status="accepted")
        result = {field["column"]: field for field in import_fields(*inputs)}
        self.assertFalse(result["O"]["usable_for_training"])
        self.assertNotIn("age_arithmetic_default", result["O"])
        self.assertEqual(result["P"]["source_target"], "0")
        self.assertEqual(result["P"]["value_status"], "stated")
        self.assertNotIn("age_arithmetic_default", result["P"])
        self.assertFalse(result["S"]["usable_for_training"])
        self.assertFalse(result["F"]["usable_for_training"])
        self.assertFalse(result["I"]["usable_for_training"])

    def test_import_rejects_changed_raw_values_missing_rows_and_cross_notice_evidence(self):
        inputs = self.approval_inputs()
        inputs[0][0]["raw_index_value"] = "changed"
        with self.assertRaisesRegex(ValueError, "Immutable"):
            import_fields(*inputs)
        inputs = self.approval_inputs()
        inputs[0].pop()
        with self.assertRaisesRegex(ValueError, "omits"):
            import_fields(*inputs)
        inputs = self.approval_inputs()
        next(row for row in inputs[0] if row["column"] == "H")["evidence_lines"] = "1"
        with self.assertRaisesRegex(ValueError, "outside"):
            import_fields(*inputs)


if __name__ == "__main__":
    unittest.main()
