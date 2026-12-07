# Data Quality Report

Run at: 2026-11-17 15:33  |  Checks: 29  |  Passed: 26  |  Errors: 0  |  Warnings: 3

| # | Category | Check | Severity | Offending rows | Threshold | Result | Note |
|---|---|---|---|---:|---:|---|---|
| 1 | completeness | raw.orders key columns not null | error | 0 | 0 | PASS |  |
| 2 | completeness | raw.orders days_since_prior null only on first order | error | 0 | 0 | PASS | NULL is expected for a customer's first order - nothing to compare against. |
| 3 | completeness | raw order lines key columns not null | error | 0 | 0 | PASS |  |
| 4 | completeness | raw.products name not null/blank | error | 0 | 0 | PASS |  |
| 5 | uniqueness | raw.orders order_id unique | error | 0 | 0 | PASS |  |
| 6 | uniqueness | raw.products product_id unique | error | 0 | 0 | PASS |  |
| 7 | uniqueness | raw prior lines (order_id, product_id) unique | error | 0 | 0 | PASS |  |
| 8 | uniqueness | raw train lines (order_id, product_id) unique | error | 0 | 0 | PASS |  |
| 9 | uniqueness | core.dim_customer user_id unique | error | 0 | 0 | PASS |  |
| 10 | validity | order_dow in 0-6 | error | 0 | 0 | PASS |  |
| 11 | validity | order_hour_of_day in 0-23 | error | 0 | 0 | PASS |  |
| 12 | validity | days_since_prior_order in 0-30 | error | 0 | 0 | PASS |  |
| 13 | validity | reordered flag is 0/1 | error | 0 | 0 | PASS |  |
| 14 | validity | eval_set in (prior, train, test) | error | 0 | 0 | PASS |  |
| 15 | validity | product names have no leading/trailing spaces | warn | 4 | 0 | WARN | Cleaned in stg_products with trim(). |
| 16 | validity | products assigned to a real department/aisle | warn | 1,258 | 0 | WARN | Source labels ~2.5% of products 'missing'. Kept and flagged is_uncategorised. |
| 17 | validity | share of order gaps capped at 30 days (pct x100) | warn | 1,149 | 0 | WARN | Instacart truncates gaps at 30 days; 30 means '30 or more'. Affects recency precision. |
| 18 | integrity | order lines -> orders | error | 0 | 0 | PASS |  |
| 19 | integrity | order lines -> products | error | 0 | 0 | PASS |  |
| 20 | integrity | products -> aisles | error | 0 | 0 | PASS |  |
| 21 | integrity | products -> departments | error | 0 | 0 | PASS |  |
| 22 | integrity | prior lines only belong to 'prior' orders | error | 0 | 0 | PASS |  |
| 23 | consistency | no reorders on a customer's first order | error | 0 | 0 | PASS |  |
| 24 | consistency | cart positions run 1..N with no gaps | error | 0 | 0 | PASS |  |
| 25 | consistency | order numbers are consecutive per customer | error | 0 | 0 | PASS |  |
| 26 | consistency | fact lines reconcile to raw (prior + train) | error | 0 | 0 | PASS |  |
| 27 | consistency | basket_size totals reconcile header vs line fact | error | 0 | 0 | PASS |  |
| 28 | consistency | cumulative spend never decreases per customer | error | 0 | 0 | PASS |  |
| 29 | consistency | every customer has exactly one latest (train/test) order | error | 0 | 0 | PASS |  |
