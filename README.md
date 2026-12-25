Setup to index death records from (initially) Tärna parish in Västmanland county, 1750-1800.

Google Gemini suggested Kraken, plus the Swedish Lion HTR models, running in a uv environment.

## Kraken environment

The installed environment uses `uv`, Python 3.13.18, Kraken 7.3 and PyTorch
2.14.0. The original setup commands were not present in the saved terminal
history; the following recreates the Kraken environment based on those
installed versions. Run it from the project directory when creating a new
environment (do not recreate an existing `.venv`):

```sh
uv venv --python 3.13.18 --prompt sdb-index .venv
uv pip install --python .venv/bin/python 'kraken==7.3' 'torch==2.14.0'
```

Activate the existing Kraken environment in each new Bash terminal:

```sh
source .venv/bin/activate
```

The prompt becomes `(sdb-index)` and `python` and `kraken` use this environment.
Run `deactivate` to leave it. This is separate from the IIIF downloader's
`iiif_download/.venv`.

The recognition model is stored at
`.models/swedish-lion-kraken-ppocrv6-medium-handwritten.safetensors`; installing
Kraken does not download that model. To segment and transcribe an image:

```sh
mkdir -p text
kraken -r -d cpu \
  -i images/C0020717_00011.jpg text/C0020717_00011.txt \
  segment -bl ocr \
  -m .models/swedish-lion-kraken-ppocrv6-medium-handwritten.safetensors -B 32
```

CPU processing was verified successfully. The installed PyTorch build includes
CUDA support, but no CUDA device was available in this environment:
`torch.cuda.is_available()` returned `False`. Use `-d cuda:0` only when a
compatible GPU and driver are available. The `-r` flag exposes the underlying
exception instead of only reporting that processing failed.

## Phase 1 baseline review

Generate the pilot's unchanged-model recognition and line coordinates:

```sh
source .venv/bin/activate
python baseline.py
```

The default image is `C0020717_00011.jpg`. To process another downloaded image:

```sh
python baseline.py C0020717_00012.jpg
```

Each run creates `baseline/<image-id>/` containing PAGE XML, recognized lines
in JSON, a local `review.html`, a run log and a manifest with source checksums,
versions and the inference command. Existing output directories are not
overwritten. Original images, weights and the spreadsheet are left unchanged.

Open `baseline/C0020717_00011/review.html` in a browser to compare numbered
line polygons with machine text. For the pilot, manually confirm:

- reading order and any missed or incorrectly split lines;
- each notice's `DBref` and first/last line numbers;
- continuations from/to adjacent images;
- which spreadsheet rows belong to each notice, including implied deaths.

The initial pilot has proposed links in
`baseline/C0020717_00011/notice-review.csv` and observations in `issues.csv`.
Links are unverified until reviewed. Confirmed special-region associations are
recorded separately in `annotations.json` and displayed in the review page;
they do not imply that all notice boundaries have been checked. The original
machine text and coordinates remain unchanged.

The image 11 pilot is now reviewed: all seven notice boundaries and reading
order are confirmed, with no continuations to/from adjacent images.
`reviewed-lines.json` preserves the human readings separately from the original
baseline, and `review-status.json` records the review and measurements.
The reviewed HTML contains manual edits; do not regenerate it over those edits.
Where its displayed machine column was edited, baseline comparisons still use
the original `lines.json`.

The pilot's character error rate is 79 edits / 2,939 reference characters
(2.69%) across 65 ordinary reviewed lines, using NFC normalization and retaining
case, punctuation and line-end markers. Attached/interlinear text and the
spurious diacritic region are excluded from this measurement. It is not
field-level indexing accuracy or a corpus-wide estimate.

No complete transcription is needed at this stage. Recognition is uncorrected
baseline output, not training ground truth. Notice-to-index links remain
unverified until reviewed; baseline generation alone does not finish Phase 1.
See [the training plan](TRAINING_PLAN.md) for the remaining phases.

## Phase 2 field provenance

The current pilot review is
`provenance/pilot-reviewed/field-review.csv`; the JSON version also includes
source-line IDs, polygons, person/event attribution and separate enrichment
facts. `raw-index.json` preserves the main sheet's A-Z text and cell attributes
for 1751-1768, including repeated DBrefs and unnumbered notices. Its unique
record IDs use source row numbers, not DBref alone. The 1769 placeholders and
helper sheets are excluded.

`provenance/review-decisions.json` records the confirmed name-formatting,
derived-patronymic, title-expansion and approximate-year policies, plus the
later corrections to lines 34 and 48. These do not change the Phase 1 baseline.
`provenance/pilot-seed.json` contains the field-evidence proposals.

To regenerate a review in a **new** directory:

```sh
source .venv/bin/activate
python phase2.py --output provenance/new-review
```

Existing output directories are never overwritten. Review `source_target`
alongside `raw_index_value`, `evidence_lines`, `provenance` and `notes`.
Provenance classifies the proposed source-only target, not every fact in the
original index cell. For example, a notice-supported summary can omit a
mother's name known only from a birth notice. The original value and separate
enrichment facts remain available.

The proposal exports keep all training/evaluation masks off.
Unknown fields, other-notice facts and administrative columns are not
automatically treated as gold labels. These structured targets are not
verbatim line-transcription labels for Kraken.

### Imported pilot review

The reviewed CSV is preserved unchanged. `approved-fields.json` and
`approval-status.json` in `provenance/pilot-reviewed/` contain the separate
import: 103 approved fields, two rejected, 14 still proposed and 42 ignored.
There are 90 usable structured targets: 73 explicit/derived values and 17
reviewed missing age components. Thirteen approved but unsupported/external
fields remain masked.

Missing age years/months/weeks/days retain a blank source target with
`provenance: not-stated` and a separate `age_arithmetic_default: "0"`.
This means presumed zero for age arithmetic, not a literal written zero.
The rejected "några månader" in notice 006 is a stated, uncertain amount;
it receives no zero default.

The birth parishes of notices 004/005 remain unusable: one comes from a birth
notice, the other from village-to-parish knowledge. Other unresolved blank
fields are not automatically absence labels. BG and birthname are naturally
sparse; their 14 still-proposed rows remain excluded. Report populated fields
and confirmed absences separately so frequent blanks do not inflate accuracy.
The rejected commentary for notice 007 retains the user's Ternstedt/genitive
correction as an unapproved replacement, not a silently approved target.

For a **newly reviewed** export, import its CSV with:

```sh
python import_phase2.py provenance/new-review
```

The importer accepts `accepted` or `approved`, validates identifiers, raw
values, source fingerprints and notice-local evidence, and computes masks
itself. It refuses existing approval outputs. Additional confirmed policies
are recorded in `provenance/import-decisions.json`; original proposals,
baseline readings, spreadsheet and model are not changed. Recognition
training has not started.

## IIIF downloader environment

The official Riksarkivet IIIF downloader is installed in `iiif_download/`.
Recreate its isolated environment with:

```sh
uv venv iiif_download/.venv
uv pip install --python iiif_download/.venv/bin/python -r iiif_download/requirements.txt
```

Run `iiif_download/.venv/bin/python iiif_download/download.py <pid>` to download
all available images for a collection into a ZIP in the current directory.

## Downloading images from Tärna E I:1

The [volume viewer](https://sok.riksarkivet.se/bildvisning/C0020717_00010)
offers downloads one image at a time. To download images 11 through 20 at full
resolution into `images/`, run:

```sh
./download-images.sh C0020717 11 20
```

Arguments are the bildid leader, start number and optional inclusive end number.
For a single image, omit the end number:

```sh
./download-images.sh C0020717 11
```

Image numbers correspond to the viewer's “Bild” numbers. Existing files are
skipped; downloads are saved in `images/` under the current directory.

The viewer sends a `Referer` header identifying `sok.riksarkivet.se`. In tests,
the IIIF manifest and images returned HTTP 403 without that header and HTTP 200
with it, including from `curl`; an authenticated browser session was not
required in those tests. Other browsers can work too: the inline browser is
not special. The unmodified Riksarkivet script sends no `Referer`, downloads
whole collections rather than ranges, and the collection for this volume
currently returns no manifest references. Its empty result is not proof that
the volume has no images.
