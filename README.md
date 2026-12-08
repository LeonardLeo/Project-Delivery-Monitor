# Project Delivery Monitor

Implementation reports record changes to project milestones, ratings and reported progress. Project Delivery Monitor compares successive reports and links extracted fields to the source page, allowing a researcher to investigate changes using the information disclosed by a selected date.

## Run the example

Python 3.11 or later.

```bash
python -m pip install -r requirements.txt
python -m monitor.demo
python -m http.server 8000 --bind 127.0.0.1
```

Open http://127.0.0.1:8000/demo/. The example uses three invented projects and nine invented reports. Select a project, set a public-availability date, compare two reports and inspect the extracted fields. Export the comparison as JSON, including source fingerprints.

## Acquire source reports

```bash
python -m monitor.acquire
python -m monitor.demo --real --db delivery.sqlite --out artifacts/source-workspace.html
```

The initial pilot requested up to eight implementation reports each for three public health and human-development projects (P171767, P167156 and P168756). The acquisition workflow retains raw API responses and PDFs by SHA-256 locally, checks explicit project identities, and records failures in `raw/audit.json`. It does not claim to retrieve the complete project archive. The [first live acquisition](https://github.com/LeonardLeo/Project-Delivery-Monitor/actions/runs/48054190525) imported 19 reports. The adapter excludes API facet objects and upgrades legacy publisher HTTP links to HTTPS; it does not follow redirects outside the publisher domain. Disclosure and external publication dates are kept separately. When both exist, the later date controls availability.

The summary-table extractor recognises explicitly headed Previous/Current rating rows as well as single-line labels. It accepts only the appropriate rating domain and retains the page and extracted row text as evidence. Missing or conflicting values remain unresolved. Report document dates and disclosure dates are distinct; reports without reliable availability dates are excluded from historical comparisons. The planned operation-closing date is extracted only from the explicitly headed key-date table; loan-level closing dates and actual closing dates are not substituted. Catalogue dates preceding document dates are preserved as conflicts and excluded from as-of comparisons. Older report cover pages also contain an explicitly revised project closing date. The layout parser can follow a headed table across one page break and handles explicit missing previous ratings. Scanned pages, revised copies of a document, historical project-metadata snapshots require further development. The expanded pilot requests up to 20 records per project. Publication variants sharing a report date and identical PDF fingerprints are explicitly inventoried, not treated as chronological changes.

## Delivery analysis

```bash
python -m monitor.delivery --cutoff 2026-12-08
```

The structured analysis groups publications by distinct report date, requiring agreement across available variants before calculating closing-date changes. It extracts loan-level financial rows and supported four-period numeric results indicators from explicitly headed tables. The original published disbursement percentage is retained rather than recomputed. Currency is retained when the legacy table explicitly identifies it. Currency and scale are not assumed where the table does not identify them, and cross-loan totals are not calculated. Legacy numeric indicator tables have separate Value and Date rows; missing previous observations are stored as null. Results include source page and extracted row text; incomplete or unsupported indicator layouts are not treated as zero. The net milestone change compares the earliest and latest available report, not the original project plan or actual delivery delay. The local research server provides a delivery analysis view with portfolio schedule comparisons, report-specific loan and indicator tables, source inspection, pagination and JSON exports.

## Longitudinal review

```bash
python -m monitor.longitudinal --cutoff 2026-12-08
```

Adjacent available report dates are compared using exact normalised section, name and unit within each project. Published indicator codes can change between reports, so they are retained as source provenance rather than assumed to be stable identifiers. Only whitespace and known decorative leading glyphs are normalised; reported previous values and dates provide an additional continuity check. Publication variants must agree; unmatched or unsupported rows are not interpreted as indicator removal. The review register identifies target revisions, repeated observation dates with changed values, backwards observation dates and reported percentage flags. Financial changes are compared only within the same printed amount-unit description. Every candidate includes source-page evidence and a stable identity tied to its evidence. The [reference analysis](https://github.com/LeonardLeo/Project-Delivery-Monitor/actions/runs/48066377999) extracted 50 loan records and 346 numeric results records. The revised matching found 230 changed records and 127 non-comparable records; 141 indicator comparisons had matching previous-observation dates and values. Review priorities are explicit rules, not predictions of project failure. The review register provides paginated candidates, earlier and later source evidence, local decision notes and decision history. Review identities bind extracted evidence and matching rules; a parser or identity-rule change may produce a new key. Prior journal entries are retained, but are not automatically transferred to a different candidate.

### Example: a repeated observation date

In the Nigerian child survival programme, the September 2022 and December 2023 implementation reports give different values for the same 8 August 2022 observation: 41.20% and 28.50% respectively. The latter report distinguishes its original survey measure from a proxy survey. The comparison flags the repeated date and revised value, rather than inferring a decline in actual coverage. See page 3 of the [2022 report](https://documents1.worldbank.org/curated/en/099935009292214262/pdf/P167156167bd945e1809a1490a19a571d0ad453b340a.pdf) and [2023 report](https://documents1.worldbank.org/curated/en/099122123105531956/pdf/P16715615c6eda0331816213fe11568c7c6.pdf).

## Narrative comparison

```bash
python -m monitor.narrative --cutoff 2026-12-08
```

Implementation-status narratives are extracted only when both explicit section boundaries are visible within three contiguous source pages. Adjacent eligible report dates are compared using literal text-segment edits, with report fingerprints and source pages retained. Missing boundaries, blank intervening pages, unknown numbered headings and conflicting publication variants remain non-comparable. Each source fragment retains its own page reference. Known running project titles, disclosure stamps and page-number footers are excluded from text comparisons. Wording changes do not establish that an event occurred, an activity was removed or project performance improved. The narrative comparison view provides paired source passages, bounded wording edits, historical filtering and report-pair export. On narrow screens, switch between earlier and later wording or display both.

## Source-page retrieval

```bash
python -m pip install -r requirements-ml.txt
python -m monitor.acquire --max-reports 20
python -m monitor.corpus
python -m monitor.retrieval --query "planned operation closing" --project P171767 --cutoff 2026-12-08
python -m monitor.retrieval
```

BuildML's pinned retrieval implementation provides BM25, local hashing-based dense retrieval and hybrid ranking. A TF-IDF baseline uses the same chunks. The scope is filtered before indexing by project, public availability and optional report ID. Results carry original report fingerprints, page numbers and exact source-text offsets. No external generative model is used. Run `python -m monitor.server --db delivery.sqlite` and open http://127.0.0.1:8000 to open the five research views: report comparison, delivery analysis, review register, narrative comparison and source search. The server reads the source database without modifying it. Local analyst decisions are stored in a separate SQLite journal, with append-only revisions and stale-write protection. Use `--journal PATH` to choose its location. Stop the server before updating the source database. In the first [verified retrieval experiment](https://github.com/LeonardLeo/Project-Delivery-Monitor/actions/runs/48057134787), TF-IDF and BuildML BM25 both achieved 100% hit rate at five results across 78 queries; mean reciprocal rank was 0.994 and 0.926 respectively. The interface defaults to TF-IDF because it ranked reference pages earlier in this experiment. The initial evaluation measures within-report page ranking against extraction-derived page references, with a separate four-query visually checked reference report. A second benchmark searches across all available reports in the project using eight fingerprinted target pages from prior visual checks. Neither experiment establishes exhaustive independent relevance labels. The local reliability check exercises concurrent reads, stale journal writes and reopening the journal without changing the source database.

## Verify

```bash
python -m unittest discover -s tests -v
python -m pip install playwright
python -m playwright install chromium
PYTHONPATH=. python tests/browser.py
```

The GitHub workflow runs both offline tests and a bounded real-source pilot. The latter needs network access. Raw reports, response files and derived databases stay out of version control. Generated example screenshots are test evidence rather than research results.

## Sources

- The World Bank: [Projects & Operations](https://datacatalog.worldbank.org/search/dataset/0037800/world-bank-projects-operations).
- The World Bank: [Documents & Reports API](https://documents.worldbank.org/en/publication/documents-reports/api).

Source-document terms apply separately from the project code. Review applicable reuse conditions before distributing report text or PDF files.
