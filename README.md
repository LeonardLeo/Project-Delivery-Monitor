# Project Delivery Monitor

Development projects publish implementation reports throughout their lifetime. A single report gives a snapshot of the planned closing date, results and financing. Following a project across several years means comparing those publications, including changes to previously reported observations.

Project Delivery Monitor brings those records into a local research workspace. It links reported changes to the original PDF pages and lets the researcher reconstruct what was publicly available on a particular date.

![Comparison of two Niger implementation reports with source evidence](docs/screenshots/report-comparison.png)

## Research examples

The reference corpus contains 33 implementation reports (320 PDF pages) for three health and nutrition programmes in Niger, Nigeria and the Democratic Republic of the Congo. Of these, 29 reports have usable public availability dates. Four conflicting dates are retained outside historical comparisons.

- In Niger, the June and August 2025 reports show a 184-day extension to the planned closing date, alongside changes to two reported ratings.
- In Nigeria, September 2022 and December 2023 reports give 41.20% and 28.50% respectively for the same 8 August 2022 observation of children sleeping under long-lasting insecticide nets. The latter report distinguishes its original survey measure from a proxy survey. The change merits investigation; it is not evidence of a decline in actual coverage.

See page 3 of the [2022 report](https://documents1.worldbank.org/curated/en/099935009292214262/pdf/P167156167bd945e1809a1490a19a571d0ad453b340a.pdf) and [2023 report](https://documents1.worldbank.org/curated/en/099122123105531956/pdf/P16715615c6eda0331816213fe11568c7c6.pdf).

## Run locally

Python 3.11 or later, with Git and network access for the initial acquisition and pinned BuildML installation.

```bash
python -m pip install -r requirements.txt -r requirements-ml.txt
python -m monitor.acquire --max-reports 20
python -m monitor.server --db delivery.sqlite
```

Open http://127.0.0.1:8000. The acquisition step requests up to 20 reports for each of the three pilot projects. It saves publisher responses and PDFs locally and records rejected or unavailable records in `raw/audit.json`. Stop the server before changing the source database. The optional `--journal PATH` argument selects a separate database for local review notes.

For an offline comparison example without downloading reports, run `python -m monitor.demo`, then `python -m http.server 8000 --bind 127.0.0.1` and open http://127.0.0.1:8000/demo/. This generates an explicitly labelled invented-data example.

## Delivery history

Explore planned closing dates on a time-scaled chart, select a report date and inspect its source page. Compare changes across report dates, requiring agreement between available same-date publications. On mobile, switch between the chart and the underlying report changes. The net schedule change describes the difference between the earliest and latest supported plans, not actual delivery delay.

![Interactive closing-date history with source evidence](docs/screenshots/portfolio-schedule.png)

Review loan-level original and revised amounts, balances and the published disbursement percentage. Currency is retained where identified; amounts are not aggregated across loans with unconfirmed units.

![Financial reporting and source evidence](docs/screenshots/loan-reporting.png)

Results tables retain baseline, previous, current and target observations with their available dates. Missing values remain null. The application flags reported percentages outside the expected range without silently changing the published data.

![Numeric results indicators](docs/screenshots/results-indicators.png)

## Review and document research

The longitudinal register uses exact normalised indicator names, sections and units within a project. Published indicator codes are preserved but not assumed to be stable across reports. Previous observation dates and values provide a continuity check. The reference analysis extracted 50 loan records and 346 numeric indicator records, identifying 230 changed records and 127 non-comparable records. Matching dates and values supported 141 indicator comparisons.

![Evidence review register with an example local decision note](docs/screenshots/review-register.png)

The priority summary filters the register directly, with earlier and later evidence displayed alongside one another on wider screens. Review decisions are stored in an append-only local journal, separate from source records. Concurrent updates cannot silently overwrite a more recent decision. Changes to parsing or matching can produce new review identities; previous journal entries remain preserved.

The narrative view compares literal wording within explicitly bounded implementation-status sections. It retains source fragments across up to three contiguous pages, excludes known running headers and footers, and highlights word-level differences. Wording differences are not inferred project events.

![Paired implementation narrative with highlighted wording differences](docs/screenshots/narrative-comparison.png)

Search source passages with TF-IDF or BuildML's BM25, hashing-based and hybrid retrieval methods. The corpus is filtered by public availability and project before indexing. Results include document fingerprints, source page and exact character offsets.

![Source-page retrieval with matching terms highlighted](docs/screenshots/source-search.png)

## Retrieval evaluation

| Method | Within-report MRR@5 (116 queries) | Project-wide MRR@5 (8 queries) |
|---|---:|---:|
| TF-IDF | 0.955 | 0.875 |
| BuildML BM25 | 0.911 | 1.000 |
| BuildML hybrid | 0.820 | 0.875 |
| BuildML hashing | 0.602 | 0.750 |

The within-report experiment uses extraction-derived reference pages. The project-wide experiment uses eight previously visually inspected target pages. These are small development evaluations, not blind or exhaustive relevance assessments. TF-IDF remains the default; BM25 is available for project-wide search. Hashing-based retrieval uses lexical features rather than pretrained semantic embeddings.

[Retrieval and local reliability results](https://github.com/LeonardLeo/Project-Delivery-Monitor/actions/runs/48068951328)

## Reproduce the analysis

```bash
python -m monitor.corpus
python -m monitor.delivery --cutoff 2026-12-08
python -m monitor.longitudinal --cutoff 2026-12-08
python -m monitor.narrative --cutoff 2026-12-08
python -m monitor.retrieval
python -m unittest discover -s tests -v
```

The validation workflow downloads the source reports, reconciles extracted fields and numerical differences, checks retrieval offsets, tests journal recovery and exercises the application on desktop, tablet and mobile. See [verification and methodology](docs/verification.md) and [screenshot provenance](docs/screenshots/README.md).

The pilot covers supported English-language PDF layouts. It does not establish complete extraction coverage, independent error labels or project outcome predictions. Source files and derived databases are not distributed with the code.

## Data sources

- World Bank: [Projects & Operations](https://datacatalog.worldbank.org/search/dataset/0037800/world-bank-projects-operations)
- World Bank: [Documents & Reports API](https://documents.worldbank.org/en/publication/documents-reports/api)

Source-document terms apply separately from the project code.
