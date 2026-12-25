# Tärna death-book adaptation plan

## Objective and confirmed constraints

Improve handwriting recognition by fine-tuning the downloaded Swedish Lion
model, then extract structured death-index records and short biographical
summaries. Deployment is for previously unread notices from 1769 through 1799.
The 1800-1803 period is already indexed.

Manual marking of notice boundaries and correction of selected names, dates,
places and lines is acceptable. Complete manual page or notice transcripts
are not a prerequisite. More source images may be downloaded. Use local
resources first; paid services are excluded.

This is a plan, not an executed training run. Dataset sizes, training duration,
learning rate and attainable accuracy must be determined by a pilot, not
assumed.

## What the available material actually supports

- The model is a Kraken `PPOCRv6Model`, medium variant, with RGB input,
  normalized line height 96 and baseline segmentation. It is a handwriting
  recognizer, not a standalone generative language model.
- Kraken 7.3 supports continuing PPOCRv6 training from this weights file.
- Available images are `C0020717_00010.jpg` through `C0020717_00020.jpg`,
  covering 1751 to part of 1754 according to the supplied description.
- In the main spreadsheet sheet, there are 294 rows whose EI:1 references
  fall in 1751-1768: 269 distinct numbered references and three unnumbered
  rows. Multiple rows can share a reference because a notice also supplies
  information about an earlier death. These counts are not a count of
  independently annotated image regions.
- The `Sida` column is empty in those records. `DBref` identifies a notice,
  not its image or bounding box.
- The index is regarded as highly accurate by its author, but it is not a
  verbatim transcription dataset. Many entries cite FB/VB or other sources
  as well as DB. Some summaries also contain external references.
- The 1769 entries are unread placeholders: exclude them from training and
  ground-truth evaluation.

**Do not train the recognizer on concatenated spreadsheet fields paired with
a whole notice image.** The field order, spelling, omitted prose and
cross-source facts do not match the characters on those image lines.

## Output contract

Preserve spreadsheet-compatible columns A-Y, excluding U/V/W, and include Z
(`Privat kommentar`). Within this requested schema:

| Column(s) | Treatment |
| --- | --- |
| A, Dölj | Ignore; reserved for later workflow. |
| B, Andrahand | Mark implied death records for relatives explicitly reported as dying before 1751. |
| C, SortNyckel | Assign deterministically when exporting; not a recognition target or unique source identity. |
| D, DBref | Preserve volume/year/notice number. Use `-` for unnumbered notices. Implied rows retain the referring notice's DBref. |
| E/F, Döddatum/BG | Use an explicit death date; if absent, use burial date and mark F. |
| G-I, names | Retain source spelling; join patronymics and capitalize names for indexing. Derive children's patronymics from named fathers, marking them derived. Do not apply these transformations to recognition ground truth. |
| J/K, occupation/address | Extract from the deceased person's evidence, not a relative's. Preserve source wording before optional normalization. |
| L, Föddatum | Use an explicit birth date if present. For approximate calculations prefer age at death before other timespans; calculate only a year. If neither birth date nor age is given, leave blank. Never invent month/day. |
| M, DP | Ignore; this is baptism date, not a calculated-date flag. |
| N-Q, age | Retain stated years/months/weeks/days and their units separately. |
| R/S, civil status/date | Extract with the correct person and event attribution. |
| T, Födförs | Extract birthplace/parish; modern place-name normalization can follow later. |
| X, Kommentarer | Evidence-based qualifications, including unnamed/stillborn and implied-person context where needed. |
| Y, Församling | Leave out of model work for now; its known value is Tärna (U). |
| Z, Privat kommentar | Short biographical summary supported only by the notice; exclude external-book enrichment from the model target. |

Dates must retain partial precision using zero-filled components, such as
`YYYY0000` or `YYYYMM00`. Keep dates as strings, not spreadsheet numbers.
Keep internal provenance for calculated birth years and burial-date substitution.
Rounding at uncertain dates and incomplete age cases still need explicit
handling before implementation. The pilot's 17270000 widowhood date is
confirmed as an approximate derived year from autumn 1690 plus 37 years
together; it is a civil-status calculation, not a birth-year calculation.

One notice can yield a primary row and additional implied rows. Generate the
additional rows only for relatives explicitly stated to have died before 1751.
Do not deduplicate them. Unnamed children must remain unnamed; do not infer
names from parents.

Use an internal record identifier separate from DBref: it must distinguish
multiple people sharing a numbered reference and multiple unnumbered notices.
Carry image coordinates, evidence text, source type and review status alongside
each proposed field, even if those are not exported to the original columns.

## Phase 1: establish a reproducible baseline

1. Preserve the original weights and spreadsheet unchanged. Record checksums,
   Kraken/Python/PyTorch versions, source image IDs and inference settings.
2. Run baseline segmentation and Swedish Lion recognition with coordinates,
   using PAGE XML or equivalent structured output, not only plain text.
3. Inspect reading order and line boundaries before treating recognition as
   the main error source. The existing plain-text sample mixes notice order;
   identify whether that comes from layout segmentation or source structure.
4. Build a notice inventory: DBref, image IDs, region(s), order and continuation
   links. A notice may span images. Link index rows to the corresponding
   notice, including all its implied-person rows.
5. Record baseline errors separately: missing/misordered lines, character
   errors, wrong person/date attribution and missing index fields.

Deliverable: a coordinate-aware baseline and manually checked notice-to-index
mapping for a pilot subset. Do not train until that mapping is reliable.

### Reviewed pilot status

Image `C0020717_00011` has seven confirmed notice mappings (1751/004-010).
The user confirmed boundaries and reading order and reported no continuations
onto adjacent images. Inserted/interlinear text and a spurious diacritic
detection are separately annotated; the baseline XML and recognized lines
remain unchanged.

Human readings are saved in `baseline/C0020717_00011/reviewed-lines.json`,
with review status and measurements in `review-status.json`. On 65 ordinary
reviewed lines, the original model has 79 character edits over 2,939 reference
characters (2.69% CER; NFC, case/punctuation/line-end markers retained).
This excludes the three attached regions and the spurious region; it is not
a field-accuracy measurement or a corpus-wide estimate. The reviewed HTML
must be preserved, not regenerated over the user's corrections.

The pilot is ready for Phase 2's field-level provenance checks. Training has
not started, and dataset expansion/held-out evaluation remain outstanding.

## Phase 2: separate usable supervision from enrichment

1. Read only `Mall 1700-talet` as the main source. Exclude helper sheets,
   formulas/control fields, blank template rows and 1769 placeholders.
2. Preserve the raw spreadsheet values before any normalization.
3. For every pilot field, classify its provenance:
   - explicitly present in the death notice;
   - derived from notice evidence, such as an age-based birth year;
   - supplied or corrected using another book;
   - unknown/not yet checked.
4. Keep other-book values separately for enrichment and reconciliation.
   Mask them out of notice-only training/evaluation when they are not
   supported by the image. A record's `DB, FB` source list alone does not
   establish which individual field came from which book.
5. Link each usable field to its person, event and source line(s). Separate
   death, burial, birth, marriage and relatives' dates explicitly.

The spreadsheet provides strong supervision for extraction and a guide to
locating important handwriting. It supplies recognition targets only after
the corresponding source text has been checked.

### Pilot provenance preparation

`phase2.py` exports the 294 trusted-range records and constructs 161 field
assessments for the seven confirmed pilot notices. The current review is
`provenance/pilot-reviewed/field-review.csv`, with full evidence in the JSON
version. It has 66 explicit and 15 derived source-target proposals, one
other-source assessment, 37 unknown assessments and 42 administrative/ignored
fields. These original proposal files retain their disabled masks.

Confirmed decisions are kept in `provenance/review-decisions.json`:
children's patronymics may be derived; source-spelled names are joined and
capitalized; H:/hust: may be expanded to hustru for indexing. Source targets
retain Janson rather than silently replacing it with the index's Jansson.
The mothers in notices 004/005 come from birth notices and are kept as
separate enrichment. Exact three months in notice 006 is not supported by
the wording "några månader", so it is not a source-only target.

The user confirmed inserted Peter (line 34), corrected banden to bonden
(line 48), and explained Olof Lars dotter as Olof Larssons dotter. These
later decisions inform Phase 2 evidence without altering the committed
Phase 1 baseline, reviewed HTML or CER calculation.

### Imported pilot approvals

The user-reviewed CSV has been imported separately using `import_phase2.py`;
it has not been overwritten. `approved-fields.json` and `approval-status.json`
record 103 approvals, two rejections, 14 pending proposals and 42 ignored
fields. Of the approvals, 73 explicit/derived values and 17 confirmed missing
age components are usable for structured extraction/evaluation. Thirteen
unsupported or external-only approvals remain masked. These are not Kraken
recognition labels.

Additional confirmed decisions are in `provenance/import-decisions.json`:

- Missing age components are presumed zero for arithmetic, but retain an
  empty literal target, `not-stated` provenance and a separate zero default.
  Absence requires a complete, confirmed notice; an uncertain stated amount
  such as notice 006's "några månader" is not an absent component.
- Birth parishes of notices 004/005 use external birth-notice or geographical
  knowledge and are not usable notice-only targets.
- BG and birthname are naturally sparse. Their 14 pending rows remain masked;
  other unsupported blanks are not automatically negative labels. Evaluate
  populated fields and reviewed absences separately.
- Notice 007's rejected commentary remains rejected. The confirmed surname
  Ternstedt (source genitive Ternstedtz) is retained as an unapproved corrected
  target, without changing literal recognition text.

The pilot's completed review decisions are now preserved and validated.
Pending sparse-field proposals, corpus-wide provenance review, recognition
ground-truth preparation and training remain outstanding.

## Phase 3: create sparse, exact recognition ground truth

Use the index to prioritize annotation, not to replace transcription.

1. Start with the downloaded images. Select complete lines containing the
   deceased's name, residence, birth/death/burial dates, age and family facts.
2. Correct those lines in the spelling actually on the image, including
   surrounding words and punctuation. A normalized date such as `17510509`
   is not the target for a handwritten phrase such as `d. 9. maji`.
3. Save each checked line image with a matching `.gt.txt`, or annotate its
   baseline and checked text in PAGE XML. Correct complete selected lines;
   leave unrelated lines unlabelled rather than pretending they are empty.
4. Include some representative non-field prose lines, especially disease and
   family descriptions needed for summaries. Training solely on names and
   numbers could harm recognition of the surrounding narrative.
5. Isolated word crops can reduce effort, but only where boundaries are
   unambiguous. Do not attach a single name/date label to an entire line
   containing other text. Prefer the same line-extraction geometry used
   during inference.
6. Use baseline predictions as drafts for correction. Never count unchecked
   predictions as gold labels. Defer pseudo-label training until validation
   demonstrates reliable filtering; do not use it on held-out material.

No complete manual notice transcripts are required. However, ordinary Kraken
recognition training still needs exact text for every included training crop.
A strict zero-transcription approach would require a different, experimental
weak-supervision method; it is not the initial implementation.

Expand to images through 1768 once the pilot is useful. Confirm the year/image
mapping before choosing a download range. Include examples across the indexed
period instead of adapting only to the first three years.

## Phase 4: evaluation partitions before training

Create fixed train, development and held-out test manifests. Choose their
sizes after the mapped dataset is counted.

- Group by complete notice and source image/spread. Keep continuations,
  overlapping crops and all implied rows from a notice in one partition.
  Do not randomly split adjacent lines.
- Include a later-year chronological holdout within 1751-1768 to test
  generalization beyond the earliest pages.
- Do not construct vocabularies or correction rules using held-out index
  values. The system must work without looking up the answer for that notice.
- Reserve manually reviewed examples of unnumbered/stillborn notices,
  partial dates, burial-only dates and implied deaths. If a rare category
  cannot populate every split, report that limitation instead of duplicating it.
- Keep selected exact line transcripts for CER/WER measurement, and
  notice-supported index labels for field evaluation. Full transcripts are
  unnecessary for evaluating extraction.

The reported 99.5% index accuracy is an author estimate, not a model target
already demonstrated or a guarantee. Set acceptance thresholds with the user
after measuring baseline errors and correction effort.

## Phase 5: fine-tune Swedish Lion, not a new recognizer

1. Use `ketos train --load` with the downloaded weights. Kraken auto-detects
   PPOCRv6; retain the existing architecture, input conventions and codec.
2. Run a bounded training smoke test on checked training lines, with a
   separate development manifest. Measure memory, elapsed time and validation
   behavior before selecting a training budget.
3. Tune conservatively using development data only. Set batch size, learning
   rate, epoch limit, augmentation and early stopping from the pilot; do not
   assume modern-GPU defaults are suitable for this machine.
4. Select the checkpoint by held-out development recognition quality,
   including names/dates and narrative lines, not training loss alone.
5. Compare original and adapted weights on the untouched test set with the
   same segmentation. Separately compare end-to-end output if segmentation
   changes, so recognition improvements are not confused with layout fixes.

The installed CLI accepts `--load`, `--training-data`, `--evaluation-data`,
`--format-type path`, and paired image/`.gt.txt` input. Training and test lists
must be created explicitly; no runnable production command is specified until
the pilot determines the necessary parameters.

If line detection is inadequate, correct the pilot boundaries first. A separate
segmentation-training project would need layout annotations; loading recognition
weights is not a way to train the segmenter.

## Phase 6: indexing and grounded summaries

Begin with an evidence-linked extraction baseline, not a second large model.
There are relatively few independent notices available for supervised
extraction, and fewer implied/stillborn examples.

1. Group ordered lines into notices using the checked layout, year headings,
   numbering and continuations. Keep unnumbered notices rather than dropping
   them.
2. Parse person/event facts and associate each date with its event. Do not
   assume that a notice's first date is always burial: the domain notes and
   current recognition sample justify checking individual wording.
3. Apply the confirmed date, implied-person and export rules deterministically.
   Keep uncertain readings and competing person assignments for review.
4. Build private summaries from a reviewed fact list: origin, parents,
   marriages, children, occupation, illness and death circumstances when
   supported. Prefer concise templates initially. A short supported summary
   is better than a fluent one inventing missing facts.
5. Compare extracted facts with the index using notice-only evidence masks.
   Existing summary prose is a reference for fact coverage, not a verbatim
   output target; external citations and cross-record references are excluded.
6. Only if this baseline leaves substantial semantic errors, evaluate a
   separate small local extraction/correction model. That model would use
   recognized notice text and evidence-linked index labels, not Swedish Lion
   weights. Its feasibility and licensing must be assessed before adoption.

Do not use name/place lists to silently replace uncertain handwriting.
Preserve the source reading and present suggested normalization separately.

## Phase 7: measure usefulness and iterate

Report:

- CER/WER on checked source lines, plus errors in names and date phrases.
- Notice detection/reading-order errors and notices missed completely.
- Field exact-match accuracy, precision and recall on supported values.
  Report by field and by explicit/derived/unknown provenance; do not let
  large numbers of empty fields inflate aggregate accuracy.
- Primary and implied-record precision/recall separately; evaluate persons
  within their referring notice, not by DBref alone.
- Partial-date precision, burial substitution and age-based year correctness.
- Summary fact coverage, wrong-person attribution and unsupported facts.
- Human correction time per notice and percentage needing review.

For 1769 onward, annotate a fresh audit sample to measure out-of-period
performance; unread placeholders cannot be used as test labels. Keep this
audit separate from any later active-learning additions.

Use targeted correction cycles: collect difficult lines/notice types from
the working training pool, correct them, retrain, and compare against the
fixed baseline. Reject checkpoints that improve average CER while worsening
important dates/names or narrative facts.

## Resources and operational limits

The inspected machine has four CPU cores/eight threads and 16 GB RAM, Intel
integrated graphics and an NVIDIA GTX 960M. Earlier PyTorch checks found no
available CUDA device; installed PyTorch is 2.14.0 with a CUDA 13.0 build.
The presence of the GTX 960M does not establish compatibility with that build.
CPU inference has been tested successfully; CPU training has not.

Run the smoke test locally first. Do not install/change system drivers as part
of this plan without a separate decision. Assess an older GPU-compatible stack
in an isolated environment only if it can still run Kraken 7.3 and PPOCRv6;
compatibility is not assumed.

Free remote compute is optional, not a dependency. Before using it, verify
availability, quotas, data-handling terms and model rights, and get approval
for the actual uploads. Do not rely on paid endpoints or promise a particular
free GPU allocation. Keep the pipeline runnable locally and logs local by
default.

## Extension to 1769-1799

The supplied notes describe changes of pastor in 1783 and 1790 and an EI:1/EI:2
transition after 1792. Do not assume unchanged handwriting/layout throughout.
Download and inspect representative target-period images before deployment.
Treat each observed hand/layout change as a separate validation slice.

Start target-period processing in assisted mode: suggested fields and summaries
with linked image evidence, followed by human approval. Add selected corrected
lines from new styles to training only after keeping a separate audit sample.
Extend the date/person/summary tests to EI:2 before bulk processing through 1799.

## Decision gates and deliverables

1. **Mapped pilot:** reliable notice/image alignment, supported-field masks,
   checked line labels and baseline measurements.
2. **Feasible training:** successful local smoke test with measured resource
   requirements; otherwise report the bottleneck before expanding annotation.
3. **Useful adaptation:** adapted weights beat the original on development
   data without critical-field regressions; confirm once on held-out test data.
4. **Useful indexing:** evidence-linked records and summaries reduce measured
   correction effort, with acceptance thresholds agreed after the pilot.
5. **Deployment:** target-era audit and hand/layout checks completed; retain
   human review until calibrated results justify changing that policy.

Implementation deliverables would be the image/notice inventory, annotated
line dataset, fixed partition manifests, original/adapted checkpoints,
reproducible training configuration, evaluation report, and spreadsheet
export with a separate provenance/review file. Training starts only after
the pilot annotations exist.
