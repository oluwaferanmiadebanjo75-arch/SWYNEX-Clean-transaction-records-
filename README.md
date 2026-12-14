# Clean Transaction Records

**SWYNEX Technologies | Data Analyst Internship | Task 1 of the Retail Profitability project (simulated)**

A reproducible Python workflow that cleans a retail transactions file, quarantines records that fail validation, and produces a clean CSV with a row-level quality log. Every one of the 525 input rows is accounted for.

> All data in this repository is **synthetic practice data** supplied by SWYNEX for the internship. It contains no real customer or student records, passwords or API keys.

## Results at a glance

| Step | Rows |
|---|---|
| Raw rows read | 525 |
| Exact duplicates removed (first copy kept) | 25 |
| Quarantined for review | 17 (10 invalid dates, 8 missing unit prices, 1 row has both) |
| **Clean rows delivered** | **483** |
| Reconciliation: 25 + 17 + 483 | = 525 (OK) |

Of the 483 clean rows, 39 are returned orders (`returned = 1`), and 444 have `line_revenue` calculated (total 699,180).

## Deliverables

| Deliverable | File |
|---|---|
| Clean CSV | `retail-sales-clean.csv` |
| Quality log (row-level) | `quality_log.csv` |
| Quality summary and reconciliation | `quality_summary.csv` |
| Validation cases (expected, observed, evidence) | `validation-log.csv` |
| Quarantined rows with reasons | `quarantined-rows.csv` |
| Duplicates removed | `duplicate-rows-removed.csv` |
| Original input (never modified) | `retail-sales-raw.csv` |
| Cleaning script | `clean_transactions.py` |
| Test runner (also re-creates the synthetic test inputs) | `run_validation.py` |
| Synthetic test inputs (made for the tests) | `synthetic_*.csv` |
| *(Note)* `synthetic_zero_byte.csv` is an empty file used by test T02. It is not stored in the repo and is re-created whenever `run_validation.py` runs. | |
| Test console log | `test_output.txt` |

## How to run

Requirements: Python 3.8 or newer. The cleaner uses only the standard library. The test runner also needs pandas (`pip install pandas`).

```bash
python clean_transactions.py        # reads retail-sales-raw.csv, writes clean, quarantine and log files
python run_validation.py      # re-runs all validation cases and rewrites validation-log.csv
```

Optional flags: `--input PATH` and `--outdir PATH`. Exit code `2` means the input file was missing, empty or had an unexpected header.

## Method

1. **Read** the raw file as text so IDs and values are not silently converted. The raw file is only ever read.
2. **Remove exact duplicates.** A row identical in all 8 fields to an earlier row is removed and the first copy is kept. Rows that only share amounts, or share an `order_id` but differ elsewhere, are not removed.
3. **Validate** each remaining row. Any row that fails a rule is quarantined and logged, not silently fixed:
   - `date` must be a real ISO calendar date (`YYYY-MM-DD`). Values such as `invalid-date`, `05/01/2026` and `2026-02-30` fail.
   - `unit_price` must be present and a number of 0 or more.
   - `quantity` must be a whole number greater than 0, `unit_cost` a number of 0 or more, and `returned` must be 0 or 1.
   - `order_id` must match `ORD-####`; `region` and `category` must not be blank.
4. **Tidy labels.** `category` is trimmed and case-normalised (for example `'home '` becomes `Home`). Each change is recorded in the quality log.
5. **Calculate** `line_revenue = quantity x unit_price` for valid, non-returned rows.
6. **Reconcile** accepted + duplicates + quarantined = raw rows.

## Assumptions and decisions

- **Duplicates are detected first**, on raw values, so a duplicated bad row counts once as a duplicate and is not double-counted as quarantined. The raw file has 12 invalid dates and 10 missing prices; 2 of each were extra copies.
- **Returned orders are kept.** They are valid transactions, but `line_revenue` is left blank because the task asks for revenue on non-returned records only.
- **Missing prices are not imputed.** Guessing a price would invent revenue, so those rows are quarantined for follow-up at source.
- **Same `order_id`, different content** would be kept and flagged `order_id_conflict_warning`, because they may be distinct transactions. None exist in the practice file (all 25 repeated IDs were exact copies). This behaviour is tested on synthetic data in T04.

## Validation

| ID | Case | Result |
|---|---|---|
| T01 | Normal input: counts and revenue total checked against an independent pandas calculation | PASS |
| T02 | Missing file, zero-byte file and header-only file | PASS |
| T03 | Rule violations: negative and fractional quantity, bad returned flag, impossible and non-ISO dates, bad cost, negative price | PASS |
| T04 | Duplicate order IDs: copies removed, distinct transactions kept, conflicts flagged | PASS |
| T05 | Category labels trimmed and normalised | PASS |

Full expected-versus-observed detail and evidence references are in `validation-log.csv`. The `synthetic_*.csv` test inputs are synthetic and created only for these tests.

## Limitations

- The rules check format and plausibility. They cannot confirm that a valid-looking price is the correct price.
- No outlier or business-rule checks (for example, cost above price) were requested, so none are applied.
- Quarantined rows are held out, not repaired. Their 17 order IDs are excluded from downstream totals unless corrected at source.
- Dates are checked for format and calendar validity only, not against an expected sales period (valid dates in this file run from 2026-01-01 to 2026-05-30).

## Author

Oluwaferanmi Adebanjo, Data Analyst Intern, SWYNEX Technologies
