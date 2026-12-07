"""
Step 4 - Data quality report on BigQuery (second line of defence after dbt tests).

dbt tests guard each model as it is built. This script runs an independent,
expectation-style suite (in the spirit of Great Expectations) across the raw
and modelled layers and writes a human-readable report:

    reports/data_quality_report.md   (for reviewers)
    reports/data_quality_results.json (for machines / CI)

Each check is a SQL query that returns the number of *offending* rows.
  severity=error -> pipeline fails if offending rows > threshold
  severity=warn  -> reported, but the pipeline continues (known data caveats)

Usage:  python quality/data_quality_checks.py      (needs GCP_PROJECT; see README)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


@dataclass
class Check:
    name: str
    category: str      # completeness | uniqueness | validity | integrity | consistency
    severity: str      # error | warn
    sql: str           # returns a single integer: number of offending rows
    threshold: int = 0
    note: str = ""
    offending: int | None = None
    passed: bool | None = None


CHECKS: list[Check] = [
    # ---------- completeness (nulls) ----------
    Check("raw.orders key columns not null", "completeness", "error",
          "select count(*) from {raw}.orders where order_id is null or user_id is null or eval_set is null "
          "or order_number is null or order_dow is null or order_hour_of_day is null"),
    Check("raw.orders days_since_prior null only on first order", "completeness", "error",
          "select count(*) from {raw}.orders where (days_since_prior_order is null) <> (order_number = 1)",
          note="NULL is expected for a customer's first order - nothing to compare against."),
    Check("raw order lines key columns not null", "completeness", "error",
          "select (select count(*) from {raw}.order_products_prior where order_id is null or product_id is null "
          "or add_to_cart_order is null or reordered is null) + (select count(*) from {raw}.order_products_train "
          "where order_id is null or product_id is null or add_to_cart_order is null or reordered is null)"),
    Check("raw.products name not null/blank", "completeness", "error",
          "select count(*) from {raw}.products where product_name is null or trim(product_name) = ''"),
    # ---------- uniqueness (duplicates) ----------
    Check("raw.orders order_id unique", "uniqueness", "error",
          "select count(*) - count(distinct order_id) from {raw}.orders"),
    Check("raw.products product_id unique", "uniqueness", "error",
          "select count(*) - count(distinct product_id) from {raw}.products"),
    Check("raw prior lines (order_id, product_id) unique", "uniqueness", "error",
          "select count(*) from (select order_id, product_id from {raw}.order_products_prior "
          "group by order_id, product_id having count(*) > 1) d"),
    Check("raw train lines (order_id, product_id) unique", "uniqueness", "error",
          "select count(*) from (select order_id, product_id from {raw}.order_products_train "
          "group by order_id, product_id having count(*) > 1) d"),
    Check("core.dim_customer user_id unique", "uniqueness", "error",
          "select count(*) - count(distinct user_id) from {core}.dim_customer"),
    # ---------- validity (ranges / domains) ----------
    Check("order_dow in 0-6", "validity", "error",
          "select count(*) from {raw}.orders where order_dow not between 0 and 6"),
    Check("order_hour_of_day in 0-23", "validity", "error",
          "select count(*) from {raw}.orders where order_hour_of_day not between 0 and 23"),
    Check("days_since_prior_order in 0-30", "validity", "error",
          "select count(*) from {raw}.orders where days_since_prior_order not between 0 and 30"),
    Check("reordered flag is 0/1", "validity", "error",
          "select count(*) from {raw}.order_products_prior where reordered not in (0, 1)"),
    Check("eval_set in (prior, train, test)", "validity", "error",
          "select count(*) from {raw}.orders where eval_set not in ('prior','train','test')"),
    Check("product names have no leading/trailing spaces", "validity", "warn",
          "select count(*) from {raw}.products where product_name <> trim(product_name)",
          note="Cleaned in stg_products with trim()."),
    Check("products assigned to a real department/aisle", "validity", "warn",
          "select count(*) from {raw}.products p join {raw}.departments d using (department_id) "
          "where d.department = 'missing'",
          note="Source labels ~2.5% of products 'missing'. Kept and flagged is_uncategorised."),
    Check("share of order gaps capped at 30 days (pct x100)", "validity", "warn",
          "select round(10000.0 * avg(case when days_since_prior_order = 30 then 1 else 0 end)) from {raw}.orders "
          "where days_since_prior_order is not null",
          note="Instacart truncates gaps at 30 days; 30 means '30 or more'. Affects recency precision."),
    # ---------- referential integrity ----------
    Check("order lines -> orders", "integrity", "error",
          "select count(*) from {raw}.order_products_prior l left join {raw}.orders o using (order_id) "
          "where o.order_id is null"),
    Check("order lines -> products", "integrity", "error",
          "select count(*) from {raw}.order_products_prior l left join {raw}.products p using (product_id) "
          "where p.product_id is null"),
    Check("products -> aisles", "integrity", "error",
          "select count(*) from {raw}.products p left join {raw}.aisles a using (aisle_id) where a.aisle_id is null"),
    Check("products -> departments", "integrity", "error",
          "select count(*) from {raw}.products p left join {raw}.departments d using (department_id) "
          "where d.department_id is null"),
    Check("prior lines only belong to 'prior' orders", "integrity", "error",
          "select count(*) from {raw}.order_products_prior l join {raw}.orders o using (order_id) "
          "where o.eval_set <> 'prior'"),
    # ---------- business-logic consistency ----------
    Check("no reorders on a customer's first order", "consistency", "error",
          "select count(*) from {core}.fct_order_items where order_number = 1 and is_reordered"),
    Check("cart positions run 1..N with no gaps", "consistency", "error",
          "select count(*) from (select order_id from {core}.fct_order_items group by order_id "
          "having max(add_to_cart_order) <> count(*) or min(add_to_cart_order) <> 1) x"),
    Check("order numbers are consecutive per customer", "consistency", "error",
          "select count(*) from (select user_id from {raw}.orders group by user_id "
          "having max(order_number) <> count(*) or min(order_number) <> 1) x"),
    Check("fact lines reconcile to raw (prior + train)", "consistency", "error",
          "select abs((select count(*) from {core}.fct_order_items) - (select count(*) from {raw}.order_products_prior) "
          "- (select count(*) from {raw}.order_products_train))"),
    Check("basket_size totals reconcile header vs line fact", "consistency", "error",
          "select abs((select sum(basket_size) from {core}.fct_orders) - (select count(*) from {core}.fct_order_items))"),
    Check("cumulative spend never decreases per customer", "consistency", "error",
          "select count(*) from (select cumulative_est_spend_usd - lag(cumulative_est_spend_usd) over "
          "(partition by user_id order by order_number) as d from {core}.fct_orders) x where d < 0"),
    Check("every customer has exactly one latest (train/test) order", "consistency", "error",
          "select count(*) from (select user_id from {core}.fct_orders group by user_id "
          "having sum(case when is_latest_order then 1 else 0 end) <> 1) x"),
]


def run() -> list[Check]:
    """Run every check against BigQuery (GCP_PROJECT, BQ_LOCATION, BQ_DATASET_PREFIX)."""
    from google.cloud import bigquery
    project = os.environ["GCP_PROJECT"]
    prefix = os.getenv("BQ_DATASET_PREFIX", "")
    client = bigquery.Client(project=project, location=os.getenv("BQ_LOCATION", "asia-southeast1"))
    names = {"raw": f"`{project}`.{prefix}raw", "core": f"`{project}`.{prefix}core"}
    checks = [Check(**{**asdict(c), "sql": c.sql.format(**names)}) for c in CHECKS]
    for c in checks:
        try:
            c.offending = int(list(client.query(c.sql).result())[0][0] or 0)
            c.passed = c.offending <= c.threshold
        except Exception as exc:  # a broken check is itself a failure
            c.offending, c.passed, c.note = -1, False, f"check errored: {exc}"
    client.close()
    return checks


def write_reports(checks: list[Check], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    (out_dir / "data_quality_results.json").write_text(
        json.dumps({"run_at": ts, "checks": [asdict(c) for c in checks]}, indent=2))
    n_err = sum(1 for c in checks if not c.passed and c.severity == "error")
    n_warn = sum(1 for c in checks if not c.passed and c.severity == "warn")
    lines = [
        "# Data Quality Report", "",
        f"Run at: {ts}  |  Checks: {len(checks)}  |  "
        f"Passed: {sum(c.passed for c in checks)}  |  Errors: {n_err}  |  Warnings: {n_warn}", "",
        "| # | Category | Check | Severity | Offending rows | Threshold | Result | Note |",
        "|---|---|---|---|---:|---:|---|---|",
    ]
    for i, c in enumerate(checks, 1):
        result = "PASS" if c.passed else ("FAIL" if c.severity == "error" else "WARN")
        lines.append(f"| {i} | {c.category} | {c.name} | {c.severity} | {c.offending:,} | "
                     f"{c.threshold:,} | {result} | {c.note} |")
    (out_dir / "data_quality_report.md").write_text("\n".join(lines) + "\n")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=REPO_ROOT / "reports")
    a = p.parse_args()
    checks = run()
    write_reports(checks, a.out)
    for c in checks:
        flag = "PASS" if c.passed else ("FAIL" if c.severity == "error" else "WARN")
        print(f"[{flag}] {c.category:<12} {c.name}  (offending={c.offending:,})")
    failed = [c for c in checks if not c.passed and c.severity == "error"]
    print(f"\n{len(checks) - len(failed)}/{len(checks)} checks OK, {len(failed)} blocking failures")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
