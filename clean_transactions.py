#!/usr/bin/env python3
"""SWYNEX Task 1 - Clean transaction records (simulated Retail profitability project).

Usage:
    python clean_transactions.py [--input retail-sales-raw.csv] [--outdir .]

The raw input file is only ever READ, never modified.
Exit codes: 0 = success, 2 = input missing / unreadable / wrong header.
"""
import argparse, csv, re, sys
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

EXPECTED_COLUMNS = ["order_id", "date", "region", "category",
                    "quantity", "unit_price", "unit_cost", "returned"]
CLEAN_COLUMNS = EXPECTED_COLUMNS + ["line_revenue"]
ORDER_ID_RE = re.compile(r"^ORD-\d{4}$")
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LOG_COLUMNS = ["raw_line", "order_id", "status", "reason", "detail"]


def parse_date(text):
    """Strict ISO date: YYYY-MM-DD with a real calendar date, nothing else."""
    if not ISO_DATE_RE.match(text):
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None


def parse_decimal(text):
    try:
        v = Decimal(text)
        return v if v.is_finite() else None
    except (InvalidOperation, ValueError):
        return None


def fmt(d):
    """Decimal -> compact string (250 stays 250, 202.37 stays 202.37)."""
    s = format(d.normalize(), "f")
    return s


def validate_row(row):
    """Return (list_of_reasons, parsed_values). Empty reasons => row is valid."""
    reasons, p = [], {}
    oid = row["order_id"].strip()
    if not ORDER_ID_RE.match(oid):
        reasons.append("invalid_order_id")
    p["order_id"] = oid

    d = parse_date(row["date"].strip())
    if d is None:
        reasons.append("invalid_date")
    p["date"] = d

    price_txt = row["unit_price"].strip()
    if price_txt == "":
        reasons.append("missing_unit_price")
        price = None
    else:
        price = parse_decimal(price_txt)
        if price is None or price < 0:
            reasons.append("invalid_unit_price")
            price = None
    p["unit_price"] = price

    qty_txt = row["quantity"].strip()
    qty = parse_decimal(qty_txt)
    if qty is None or qty != qty.to_integral_value() or qty <= 0:
        reasons.append("invalid_quantity")
        qty = None
    p["quantity"] = qty

    cost = parse_decimal(row["unit_cost"].strip())
    if cost is None or cost < 0:
        reasons.append("invalid_unit_cost")
        cost = None
    p["unit_cost"] = cost

    if row["returned"].strip() not in ("0", "1"):
        reasons.append("invalid_returned_flag")
    p["returned"] = row["returned"].strip()

    p["region"] = row["region"].strip()
    p["category"] = row["category"].strip().title()   # trim + normalise case
    if p["region"] == "":
        reasons.append("missing_region")
    if p["category"] == "":
        reasons.append("missing_category")
    return reasons, p


def clean(input_path, outdir):
    input_path, outdir = Path(input_path), Path(outdir)
    if not input_path.is_file():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    with open(input_path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError("Input file is empty (no header row).")
        if [c.strip() for c in reader.fieldnames] != EXPECTED_COLUMNS:
            raise ValueError(f"Unexpected header: {reader.fieldnames}")
        raw_rows = [(i, r) for i, r in enumerate(reader, start=2)]  # line 1 = header

    outdir.mkdir(parents=True, exist_ok=True)

    seen, first_line = set(), {}
    log, clean_rows, quarantined, dupes = [], [], [], []

    for line, row in raw_rows:
        key = tuple(row[c] for c in EXPECTED_COLUMNS)            # exact, raw values
        if key in seen:                                           # step 1: exact duplicate
            first = first_line[key]
            dupes.append((line, row))
            log.append([line, row["order_id"], "duplicate_removed", "exact_duplicate",
                        f"identical to raw line {first}; first copy kept"])
            continue
        seen.add(key); first_line[key] = line

        reasons, p = validate_row(row)                            # step 2: validate
        if reasons:
            quarantined.append((line, row, reasons))
            field_of = {"invalid_order_id": "order_id", "invalid_date": "date",
                        "missing_unit_price": "unit_price", "invalid_unit_price": "unit_price",
                        "invalid_quantity": "quantity", "invalid_unit_cost": "unit_cost",
                        "invalid_returned_flag": "returned", "missing_region": "region",
                        "missing_category": "category"}
            detail = "; ".join(f"{field_of[r]}={row[field_of[r]]!r}" for r in reasons)
            log.append([line, row["order_id"], "quarantined", ";".join(reasons), detail])
            continue

        returned = p["returned"] == "1"                           # step 3: revenue
        revenue = "" if returned else fmt(p["quantity"] * p["unit_price"])
        clean_rows.append({"order_id": p["order_id"], "date": p["date"].isoformat(),
                           "region": p["region"], "category": p["category"],
                           "quantity": fmt(p["quantity"]), "unit_price": fmt(p["unit_price"]),
                           "unit_cost": fmt(p["unit_cost"]), "returned": p["returned"],
                           "line_revenue": revenue})
        notes = []
        if row["category"] != p["category"]:
            notes.append(f"category {row['category']!r} -> {p['category']!r}")
        if returned:
            notes.append("returned=1: kept, line_revenue left blank")
        log.append([line, row["order_id"], "accepted", "cleaned" if notes else "ok", "; ".join(notes)])

    # warning: same order_id, different content, both accepted (kept - distinct transactions)
    ids = {}
    for r in clean_rows:
        ids.setdefault(r["order_id"], 0); ids[r["order_id"]] += 1
    conflicts = sorted(i for i, n in ids.items() if n > 1)
    for entry in log:
        if entry[2] == "accepted" and entry[1] in conflicts:
            entry[3] = "order_id_conflict_warning"
            entry[4] = (entry[4] + "; " if entry[4] else "") + \
                "same order_id appears on another accepted row with different content; both kept"

    def write(path, cols, rows):
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh); w.writerow(cols); w.writerows(rows)

    write(outdir / "retail-sales-clean.csv", CLEAN_COLUMNS,
          [[r[c] for c in CLEAN_COLUMNS] for r in clean_rows])
    write(outdir / "quarantined-rows.csv", ["raw_line", "reasons"] + EXPECTED_COLUMNS,
          [[l, ";".join(rs)] + [r[c] for c in EXPECTED_COLUMNS] for l, r, rs in quarantined])
    write(outdir / "duplicate-rows-removed.csv", ["raw_line"] + EXPECTED_COLUMNS,
          [[l] + [r[c] for c in EXPECTED_COLUMNS] for l, r in dupes])
    write(outdir / "quality_log.csv", LOG_COLUMNS, log)

    reason_counts = {}
    for _, _, rs in quarantined:
        for r in rs:
            reason_counts[r] = reason_counts.get(r, 0) + 1
    n_raw = len(raw_rows)
    summary = [
        ("raw_rows_read", n_raw, "Data rows in the input file (header excluded)"),
        ("exact_duplicates_removed", len(dupes), "Rows identical in all 8 fields to an earlier row; first copy kept"),
        ("rows_after_dedup", n_raw - len(dupes), "raw_rows_read - exact_duplicates_removed"),
        ("quarantined_rows", len(quarantined), "Rows failing a validation rule (kept out of the clean file)"),
    ] + [(f"  quarantined_{k}", v, "A row can fail more than one rule, so these can sum to more than quarantined_rows")
         for k, v in sorted(reason_counts.items())] + [
        ("accepted_rows", len(clean_rows), "Rows written to retail-sales-clean.csv"),
        ("accepted_returned_rows", sum(r["returned"] == "1" for r in clean_rows), "Accepted rows with returned=1 (line_revenue blank)"),
        ("accepted_rows_with_revenue", sum(r["line_revenue"] != "" for r in clean_rows), "Accepted rows with line_revenue computed"),
        ("category_labels_normalised", sum(1 for e in log if "category" in e[4] and e[2] == "accepted"), "Accepted rows whose category label was trimmed / case-fixed"),
        ("order_id_conflicts", len(conflicts), "order_ids on >1 accepted row with different content (kept, flagged)"),
        ("reconciliation_ok", int(n_raw == len(dupes) + len(quarantined) + len(clean_rows)),
         "1 if accepted + duplicates + quarantined == raw rows"),
    ]
    write(outdir / "quality_summary.csv", ["metric", "value", "note"], summary)
    return {m.strip(): v for m, v, _ in summary}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", default="retail-sales-raw.csv")
    ap.add_argument("--outdir", default=".")
    a = ap.parse_args(argv)
    try:
        s = clean(a.input, a.outdir)
    except (FileNotFoundError, ValueError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    for k, v in s.items():
        print(f"{k:32s} {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
