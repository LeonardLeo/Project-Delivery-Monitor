# Verification and methodology

## Reference corpus

The reference pilot uses project IDs P171767, P167156 and P168756. Acquisition records the raw publisher response and PDF fingerprints. A report is accepted only when its project identity can be found in the opening pages. Legacy publisher HTTP links are upgraded to HTTPS, and redirects are restricted to the publisher domain.

The corpus contains 33 reports and 320 pages. Four reports have conflicting availability dates; the remaining 29 are eligible for historical analysis. Report date and external publication/disclosure dates are distinct. When both publication dates exist, the later one controls availability.

## Analytical checks

The [reference longitudinal workflow](https://github.com/LeonardLeo/Project-Delivery-Monitor/actions/runs/48067372153) verifies 373 review candidates, 644 source references and 163 numeric differences. The source audit also checks 207 report-field evidence entries and 396 structured delivery rows. Independently inspected examples cover planned closing dates, ratings, loan amounts and the Nigerian repeated-date observation.

The [multi-page narrative workflow](https://github.com/LeonardLeo/Project-Delivery-Monitor/actions/runs/48069748151) verifies 25 sections, including 13 whose boundaries span pages, and 29 retained page fragments. Unsupported or conflicting sections are excluded.

These procedures measure extraction consistency with stored page text and selected reference values. They do not measure comprehensive extraction precision or recall against an independently annotated corpus.

## Retrieval

BuildML is pinned to commit `b187b4e51687695816dd6cfc4cb94460a8ecc229`. The same passage boundaries are used by each method. The within-report test measures target-page retrieval against resolved field evidence. The project-wide test uses eight fingerprinted references from earlier visual source checks and validates character offsets and historical scope.

Run `python -m monitor.retrieval` and `PYTHONPATH=. python tests/project_retrieval_audit.py` after acquisition. The query set is a development benchmark rather than blind evaluation.

## Local reliability

The [loopback reliability workflow](https://github.com/LeonardLeo/Project-Delivery-Monitor/actions/runs/48068951328) checked 48 concurrent responses across one, four and eight clients, six invalid request cases, one accepted and one rejected simultaneous journal update, and journal reopening. The original source database hash did not change. This is a bounded local workload, not production load testing or a comprehensive security audit.

The application binds to localhost. Its source database is read-only, and the journal requires same-origin writes. It is not a multi-user hosted service.

## Reproduction

The validation workflow executes unit tests, reference extraction checks, cross-artifact reconciliation, retrieval experiments, browser interactions and screenshot capture. Run the individual scripts under `tests/` from the repository root after acquiring data. Browser tests use Playwright Chromium. The original publisher archive may change; the reference checks pin selected report fingerprints and surface differences rather than silently substituting documents.
