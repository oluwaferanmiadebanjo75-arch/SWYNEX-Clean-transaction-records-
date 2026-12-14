#!/usr/bin/env python3
"""Runs the validation cases for SWYNEX Task 1 and writes validation-log.csv.

Expected values for the real dataset are computed INDEPENDENTLY with pandas (the cleaner itself
uses the csv module), so a pass means two separate implementations agree.
All files under  are SYNTHETIC, made for these tests (no real data).
Run from the repo folder:  python run_validation.py
"""
import csv, hashlib, io, subprocess, sys, tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import clean_transactions as ct

RAW = ROOT / "retail-sales-raw.csv"
SYN = ROOT
HDR = ",".join(ct.EXPECTED_COLUMNS)
results = []


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def rows(p): return list(csv.DictReader(open(p, newline="")))
def run(inp, out):
    e, o = io.StringIO(), io.StringIO()
    with redirect_stderr(e), redirect_stdout(o):
        code = ct.main(["--input", str(inp), "--outdir", str(out)])
    return code, o.getvalue(), e.getvalue().strip()
def record(tid, case, expected, observed, ok, evidence):
    results.append([tid, case, expected, observed, "PASS" if ok else "FAIL", evidence])
    print(f"{tid} [{'PASS' if ok else 'FAIL'}] {case}\n   expected: {expected}\n   observed: {observed}\n   evidence: {evidence}\n")

# ---- synthetic inputs (SYNTHETIC - created for testing) --------------------------------------
SYN.mkdir(exist_ok=True)
(SYN / "synthetic_constraint_violations.csv").write_text("\n".join([HDR,
    "ORD-9001,2026-01-05,North,Home,2,80,50.00,0",       # line 2 valid
    "ORD-9002,2026-01-06,North,Home,-3,80,50.00,0",      # line 3 negative quantity
    "ORD-9003,2026-01-07,North,Home,2.5,80,50.00,0",     # line 4 fractional quantity
    "ORD-9004,2026-01-08,North,Home,2,80,50.00,2",       # line 5 returned flag not 0/1
    "ORD-9005,2026-02-30,North,Home,2,80,50.00,0",       # line 6 impossible date
    "ORD-9006,05/01/2026,North,Home,2,80,50.00,0",       # line 7 non-ISO date
    "ORD-9007,2026-01-09,North,Home,2,80,abc,0",         # line 8 non-numeric cost
    "ORD-9008,2026-01-10,North,Home,2,-80,50.00,0",      # line 9 negative price
]) + "\n")
(SYN / "synthetic_empty_header_only.csv").write_text(HDR + "\n")
(SYN / "synthetic_zero_byte.csv").write_text("")
(SYN / "synthetic_duplicates_and_conflicts.csv").write_text("\n".join([HDR,
    "ORD-9101,2026-01-05,East,Office,3,120,70.00,0",     # line 2 first copy
    "ORD-9101,2026-01-05,East,Office,3,120,70.00,0",     # line 3 exact duplicate
    "ORD-9101,2026-01-05,East,Office,3,120,70.00,0",     # line 4 exact duplicate
    "ORD-9102,2026-01-06,East,Office,3,120,70.00,0",     # line 5 same amounts, different order -> keep
    "ORD-9103,2026-01-07,West,Home,1,250,100.00,0",      # line 6 \\ same order_id,
    "ORD-9103,2026-01-08,West,Home,4,250,100.00,0",      # line 7 / different content -> keep both, flag
]) + "\n")

# ---- T01 normal case on the real practice file ------------------------------------------------
tmp = Path(tempfile.mkdtemp())
before = sha(RAW)
code, _, _ = run(RAW, tmp)
df = pd.read_csv(RAW, dtype=str, keep_default_na=False)
dd = df.drop_duplicates(keep="first")
bad_date = pd.to_datetime(dd["date"], format="%Y-%m-%d", errors="coerce").isna()
no_price = dd["unit_price"].str.strip() == ""
exp = dict(raw=len(df), dups=int(df.duplicated().sum()), quarantined=int((bad_date | no_price).sum()))
exp["accepted"] = exp["raw"] - exp["dups"] - exp["quarantined"]
ok_rows = dd[~(bad_date | no_price)]
exp["with_revenue"] = int((ok_rows["returned"] == "0").sum())
exp["revenue_sum"] = float((ok_rows[ok_rows["returned"] == "0"]["quantity"].astype(int) *
                            ok_rows[ok_rows["returned"] == "0"]["unit_price"].astype(float)).sum())
cl = pd.read_csv(tmp / "retail-sales-clean.csv", dtype=str, keep_default_na=False)
obs = dict(raw=len(df), dups=len(rows(tmp / "duplicate-rows-removed.csv")),
           quarantined=len(rows(tmp / "quarantined-rows.csv")), accepted=len(cl),
           with_revenue=int((cl["line_revenue"] != "").sum()),
           revenue_sum=float(pd.to_numeric(cl["line_revenue"]).sum()))
checks = [code == 0, obs == exp, obs["raw"] == obs["dups"] + obs["quarantined"] + obs["accepted"],
          cl["order_id"].is_unique, sha(RAW) == before,
          not (cl["date"] == "invalid-date").any(), not (cl["unit_price"] == "").any()]
record("T01", "Normal input: full practice file (525 rows)",
       f"{exp['raw']} raw = {exp['dups']} duplicates + {exp['quarantined']} quarantined + {exp['accepted']} accepted; "
       f"{exp['with_revenue']} rows with revenue, total {exp['revenue_sum']:.0f}; order_id unique in clean; raw file unchanged (computed independently with pandas)",
       f"{obs['raw']} raw = {obs['dups']} + {obs['quarantined']} + {obs['accepted']}; {obs['with_revenue']} rows with revenue, total {obs['revenue_sum']:.0f}; "
       f"unique order_id={cl['order_id'].is_unique}; raw SHA-256 unchanged={sha(RAW) == before}; exit code {code}",
       all(checks), "retail-sales-clean.csv, *.csv, quality_summary.csv, test_output.txt")

# ---- T02 missing / empty input ----------------------------------------------------------------
tmp = Path(tempfile.mkdtemp())
c1, _, e1 = run(tmp / "does-not-exist.csv", tmp / "o1")
c2, _, e2 = run(SYN / "synthetic_zero_byte.csv", tmp / "o2")
c3, o3, _ = run(SYN / "synthetic_empty_header_only.csv", tmp / "o3")
s3 = {r["metric"].strip(): r["value"] for r in rows(tmp / "o3/quality_summary.csv")}
clean3 = (tmp / "o3/retail-sales-clean.csv").read_text().splitlines()
ok = (c1 == 2 and "not found" in e1 and not (tmp / "o1/retail-sales-clean.csv").exists()
      and c2 == 2 and c3 == 0 and s3["raw_rows_read"] == "0" and s3["accepted_rows"] == "0"
      and s3["reconciliation_ok"] == "1" and len(clean3) == 1)
record("T02", "Missing or empty input",
       "Missing file -> exit 2 + clear error, no output written; zero-byte file -> exit 2; header-only file -> exit 0, 0 rows, header-only clean CSV, reconciliation OK",
       f"Missing file: exit {c1}, '{e1}', output created={ (tmp/'o1/retail-sales-clean.csv').exists() }; zero-byte: exit {c2}; "
       f"header-only: exit {c3}, raw_rows_read={s3['raw_rows_read']}, accepted_rows={s3['accepted_rows']}, clean file lines={len(clean3)}, reconciliation_ok={s3['reconciliation_ok']}",
       ok, "synthetic_zero_byte.csv, synthetic_empty_header_only.csv, test_output.txt")

# ---- T03 constraint violations ----------------------------------------------------------------
tmp = Path(tempfile.mkdtemp())
code, _, _ = run(SYN / "synthetic_constraint_violations.csv", tmp)
q = {int(r["raw_line"]): r["reasons"] for r in rows(tmp / "quarantined-rows.csv")}
acc = [r["order_id"] for r in rows(tmp / "retail-sales-clean.csv")]
exp_q = {3: "invalid_quantity", 4: "invalid_quantity", 5: "invalid_returned_flag", 6: "invalid_date",
         7: "invalid_date", 8: "invalid_unit_cost", 9: "invalid_unit_price"}
record("T03", "Constraint violation: rows that break documented rules",
       "Only ORD-9001 accepted; lines 3-9 quarantined: 3,4 invalid_quantity; 5 invalid_returned_flag; 6,7 invalid_date; 8 invalid_unit_cost; 9 invalid_unit_price",
       f"Accepted: {acc}; quarantined: " + ", ".join(f"{k}:{v}" for k, v in sorted(q.items())),
       code == 0 and acc == ["ORD-9001"] and q == exp_q,
       "synthetic_constraint_violations.csv (SYNTHETIC), quality_log.csv format, test_output.txt")

# ---- T04 duplicates: first copy kept, distinct transactions kept; same order_id conflict flagged
tmp = Path(tempfile.mkdtemp())
code, _, _ = run(SYN / "synthetic_duplicates_and_conflicts.csv", tmp)
dl = {int(r["raw_line"]): r for r in rows(tmp / "duplicate-rows-removed.csv")}
log = rows(tmp / "quality_log.csv")
acc = [(r["order_id"], r["date"]) for r in rows(tmp / "retail-sales-clean.csv")]
st = {int(r["raw_line"]): r for r in log}
ok = (code == 0 and sorted(dl) == [3, 4]
      and acc == [("ORD-9101", "2026-01-05"), ("ORD-9102", "2026-01-06"), ("ORD-9103", "2026-01-07"), ("ORD-9103", "2026-01-08")]
      and "raw line 2" in st[3]["detail"] and st[6]["reason"] == "order_id_conflict_warning"
      and st[7]["reason"] == "order_id_conflict_warning")
record("T04", "Duplicate order IDs: exact copies removed, distinct transactions kept",
       "Lines 3 and 4 removed as copies of line 2 (first kept); ORD-9102 (same amounts, new id) kept; both ORD-9103 rows (same id, different content) kept and flagged order_id_conflict_warning",
       f"Removed lines: {sorted(dl)}; accepted: {acc}; line 3 log: '{st[3]['detail']}'; line 6/7 reason: {st[6]['reason']}/{st[7]['reason']}",
       ok, "synthetic_duplicates_and_conflicts.csv (SYNTHETIC), quality_log.csv format")

# ---- T05 category trimming on the real file -----------------------------------------------------
raw_bad = sorted(set(df["category"]) - {"Accessories", "Electronics", "Home", "Office"})
tmp = Path(tempfile.mkdtemp()); run(RAW, tmp)
cl = pd.read_csv(tmp / "retail-sales-clean.csv", dtype=str, keep_default_na=False)
cats = sorted(cl["category"].unique())
r0164 = cl[cl["order_id"] == "ORD-0164"]["category"].tolist()
record("T05", "Category labels trimmed and case-normalised (practice file)",
       f"Raw has untidy labels {raw_bad}; clean file has exactly 4 labels: Accessories, Electronics, Home, Office; ORD-0164 'home ' -> 'Home'",
       f"Clean labels: {cats}; ORD-0164 category: {r0164}",
       cats == ["Accessories", "Electronics", "Home", "Office"] and r0164 == ["Home"],
       "retail-sales-clean.csv, quality_log.csv (rows with \"category 'x ' -> 'X'\")")

with open(ROOT / "validation-log.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh); w.writerow(["test_id", "test_case", "expected", "observed", "pass_fail", "evidence"]); w.writerows(results)
failed = [r[0] for r in results if r[4] != "PASS"]
print("SUMMARY:", f"{len(results) - len(failed)}/{len(results)} passed", f"FAILED: {failed}" if failed else "")
sys.exit(1 if failed else 0)
