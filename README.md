# Instacart Market Basket — End-to-End ELT Pipeline & Analysis
**Module 2 Assignment · Group 4** · Data Science & AI

We built a reproducible ELT data platform on **Google Cloud**. It loads Instacart's 6 raw CSV files (≈ 37 million rows) straight into **BigQuery**. **dbt** then models them into a **star schema** inside BigQuery, guarded by **89 automated quality checks**, and serves analyst-ready tables to a **Jupyter / SQLAlchemy / pandas** analysis, a **Streamlit** dashboard and an executive slide deck.

| Deliverable | Where |
|---|---|
| Extract & load into BigQuery (6 CSV files → BigQuery dataset `raw`) | [`ingestion/load_bigquery.py`](ingestion/load_bigquery.py) |
| Star schema + ELT (dbt on BigQuery) | [`instacart_dbt/`](instacart_dbt/) |
| Data-quality testing | dbt tests in `instacart_dbt/models/**.yml` + `instacart_dbt/tests/`, and [`quality/data_quality_checks.py`](quality/data_quality_checks.py) → [`reports/data_quality_report.md`](reports/data_quality_report.md) |
| Analysis notebook | [`notebooks/instacart_analysis.ipynb`](notebooks/instacart_analysis.ipynb) |
| Visualisation code | [`src/viz.py`](src/viz.py) (all charts → `reports/figures/`) |
| Interactive dashboard (Streamlit) | [`dashboard/app.py`](dashboard/app.py): `streamlit run dashboard/app.py` |
| Orchestration & scheduling (optional) | [`orchestration/run_pipeline.py`](orchestration/run_pipeline.py), [`.github/workflows/pipeline.yml`](.github/workflows/pipeline.yml), [`orchestration/schedule_examples.md`](orchestration/schedule_examples.md) |
| Architecture diagrams (draw.io) | [`docs/architecture.drawio`](docs/architecture.drawio) (2 pages: pipeline, star schema) |
| Executive slide deck | [`slides/`](slides/) (link + exported PPTX/PDF); charts from [`src/make_deck_figures.py`](src/make_deck_figures.py) |

---

## 1. Quick start

### 1.1 Running on Google BigQuery (production)
One-time GCP setup:
```bash
gcloud auth application-default login                    # or set GOOGLE_APPLICATION_CREDENTIALS to a service-account key
gcloud services enable bigquery.googleapis.com
```
The account needs the *BigQuery Data Editor* and *BigQuery Job User* roles.

```bash
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
# put the 6 Instacart CSVs in ./Data  (aisles, departments, products, orders,
#                                       order_products__prior, order_products__train)
export GCP_PROJECT=<your-project-id>                     # Windows: set GCP_PROJECT=...
export BQ_LOCATION=asia-southeast1                       # default (Singapore)
python orchestration/run_pipeline.py                     # load → dbt build in BigQuery → DQ → refresh notebook
streamlit run dashboard/app.py                           # dashboard (reads the BigQuery marts)
pytest -q                                                # offline tests, no GCP needed
```
Each step can also run alone: `python ingestion/load_bigquery.py [--dry-run]`, `cd instacart_dbt && dbt build --profiles-dir .`, `python quality/data_quality_checks.py`.

> **Status:** the BigQuery pipeline has been verified offline. All dbt models and tests compile to valid BigQuery SQL, the 29 quality checks parse as BigQuery SQL, and the loader and quality suite behave correctly against a mocked BigQuery client (see `tests/test_pipeline.py`). The findings, notebook outputs and quality results in this repo come from an earlier full-data run of the same dbt models on a local warehouse, before we moved to BigQuery. A first live run needs your GCP project and credentials and will refresh them.

---

## 2. Architecture

```mermaid
flowchart LR
    A[6 Instacart CSV files<br/>681 MB · 37M rows] -->|load_bigquery.py<br/>BigQuery load jobs<br/>explicit schema| B[(raw · Bronze)]
    subgraph BQ[Google BigQuery]
      B --> C[staging<br/>dbt views · Silver<br/>clean · dedupe · flag]
      C --> D[core<br/>STAR SCHEMA · Gold<br/>3 dims + 2 facts]
      S[reference<br/>price seed] --> D
      D --> E[marts<br/>11 aggregates]
    end
    D -. 60 dbt tests .-> Q{Quality gates}
    E -. 29-check DQ suite .-> Q
    E -->|SQLAlchemy + pandas| F[Jupyter analysis<br/>src/viz.py]
    E -->|SQLAlchemy| H[Streamlit dashboard]
    F --> G[Exec deck · README · DQ report]
    O[[run_pipeline.py · GitHub Actions nightly]] -.orchestrates.-> A
```

**ELT on Google Cloud.** Extract and Load are one Python step. `load_bigquery.py` sends each CSV file straight to a BigQuery load job, which writes one table per file in the `raw` dataset. Each job uses an explicit schema (no type guessing), `WRITE_TRUNCATE` (a reload replaces the table rather than duplicating it) and `max_bad_records=0` (any unreadable row fails the load). Each table's row count is checked against the number of data rows in its file and logged in `raw._load_audit`. All Transformation happens **inside BigQuery** with dbt.

**BigQuery physical design.** Each layer is its own dataset (`raw`, `staging`, `core`, `marts`, `reference`) in `asia-southeast1`; set `BQ_DATASET_PREFIX` (e.g. `instacart_`) to group them in a shared project. `fct_order_items` (33.8M rows) is **partitioned by `tenure_month`** (integer range) and **clustered by `product_id`, `user_id`**. `fct_orders` is clustered by `user_id`, `time_slot_key`. Queries filtering on a product, customer or period therefore scan only the blocks they need. Dashboards read the small marts, never the 33.8M-row fact.

**SQL helpers.** `instacart_dbt/macros/sql_helpers.sql` holds the few BigQuery idioms used across models (casts, regex, median via `APPROX_QUANTILES`, number series via `GENERATE_ARRAY`), so each is written once.

**Layers (medallion-style — maps directly onto our Bronze / Silver / Gold design):**
- **raw = Bronze** — exact copy of the 6 source files in BigQuery (dataset `raw`) + a `_load_audit` table (row counts, timings) for lineage.
- **staging = Silver** — dbt *views*: typed, trimmed, de-duplicated, flags (`is_first_order`, `is_gap_capped`, `is_organic`, `is_uncategorised`). Cheap, always in sync with raw.
- **core = Gold (star schema)** — `dim_product`, `dim_customer` (our planned *dim_user*), `dim_time_slot` (*dim_time*), `fct_order_items`, `fct_orders`, materialised as tables.
- **marts = Gold (business-ready)** — pre-aggregated, business-named tables that analysts and BI tools hit directly.

### 2.1 Tool choices — and why

| Need | Chosen | Alternatives considered | Why this choice |
|---|---|---|---|
| Warehouse | **Google BigQuery** | Snowflake, Redshift, PostgreSQL | Serverless and columnar: no servers to manage, scales from 37M rows to billions, pay per query. Partitioning and clustering keep scans (and cost) small. Native to Google Cloud. |
| Extract & load | **Python + BigQuery load jobs, straight from the CSV files** | Parquet staging in Cloud Storage, pandas `to_gbq`, Fivetran | The simplest reliable route: one step, no extra storage to manage. BigQuery parses the files itself, so nothing is held in memory (pandas would need several GB of RAM for the 577 MB order-lines file). Explicit schema, `WRITE_TRUNCATE` makes reloads idempotent, and row counts are checked against the files. Load jobs carry no query cost. |
| Transformation | **dbt (dbt-bigquery)** | Dataform, hand-written SQL scripts, pandas | Version-controlled SQL, automatic dependency ordering (`ref()`), built-in testing and documentation, industry standard → easy hand-over. |
| Data quality | **dbt tests + custom SQL expectation suite** | Great Expectations | dbt tests run *inside* the build and stop bad data reaching marts; the Python suite gives a second, independent check across layers plus a readable report. Great Expectations would add a heavy dependency for the same checks. |
| Analysis | **SQLAlchemy + pandas + matplotlib** in Jupyter | BigQuery console, Tableau | Required by the brief; `src/warehouse.py` connects SQLAlchemy to BigQuery (`sqlalchemy-bigquery`), so the notebook and dashboard share one connection. |
| Orchestration | **Python orchestrator + GitHub Actions (CI + nightly BigQuery build)** | Cloud Composer (Airflow), Dagster | Four sequential steps don't justify an Airflow server yet. The orchestrator is fail-fast and logged, and the same steps map one-to-one onto a Cloud Composer DAG when needed. |

---

## 3. Data warehouse design — star schema

```mermaid
erDiagram
    dim_customer   ||--o{ fct_orders      : places
    dim_time_slot  ||--o{ fct_orders      : "placed in"
    fct_orders     ||--|{ fct_order_items : contains
    dim_product    ||--o{ fct_order_items : "sold as"
    dim_customer   ||--o{ fct_order_items : buys
    dim_time_slot  ||--o{ fct_order_items : "placed in"

    fct_order_items {
        int order_id PK
        int product_id PK
        int user_id FK
        int time_slot_key FK
        int add_to_cart_order
        bool is_reordered
        int quantity
        double est_line_value_usd
        int tenure_month
    }
    fct_orders {
        int order_id PK
        int user_id FK
        int time_slot_key FK
        int order_number
        double days_since_prior_order
        int customer_day
        int tenure_month
        int basket_size
        double reorder_rate
        double est_order_value_usd
        double cumulative_est_spend_usd
    }
    dim_product {
        int product_id PK
        string product_name
        string aisle
        string department
        bool is_organic
        double est_unit_price_usd
    }
    dim_customer {
        int user_id PK
        int total_orders
        double avg_days_between_orders
        double avg_basket_size
        double reorder_rate
        string customer_segment
    }
    dim_time_slot {
        int time_slot_key PK
        string day_name
        int order_hour_of_day
        string day_part
        bool is_weekend
    }
```

| Table | Grain | Rows |
|---|---|---:|
| `fct_order_items` | one product in one order (finest grain) | 33,819,106 |
| `fct_orders` | one order | 3,421,083 |
| `dim_customer` | one customer | 206,209 |
| `dim_product` | one product (aisle & department denormalised in) | 49,688 |
| `dim_time_slot` | one day-of-week × hour | 168 |

### 3.1 Schema design justification
- **Star, not snowflake.** Aisle and department (134 and 21 rows) are folded into `dim_product`. Every analytical question is then *one join* from a fact to a dimension — simpler SQL for analysts, and faster on a columnar engine than chaining `products → aisles → departments`.
- **Two facts at two grains.** Product questions (top sellers, reorder rate, basket affinity) need the line grain; customer/trend questions (basket size, gaps, running spend) need the order grain. Keeping `fct_orders` avoids re-aggregating 33.8M lines for every order-level query (≈ 10× fewer rows scanned) and is where the **derived totals** live: `basket_size`, `reordered_items`, `est_order_value_usd`, `cumulative_items`, `cumulative_est_spend_usd` (customer spend over time).
- **A time dimension without dates.** Instacart provides only day-of-week and hour, so `dim_time_slot` (168 rows) carries readable attributes (`day_name`, `day_part`, `is_weekend`). We also **reconstruct a customer timeline** (`customer_day` = running sum of `days_since_prior_order`; `tenure_month` = 30-day bucket) to support monthly trend analysis.
- **Conformed keys.** `user_id`, `product_id`, `time_slot_key` are shared by both facts so the same dimension filters work everywhere.
- **Business logic in one place.** Customer segments are defined once in `dim_customer`, so the notebook, deck and any future dashboard all use the same definition.
- **Marts on top** pre-compute the heaviest aggregations (`mart_product_performance` scans 33.8M rows once, then answers in milliseconds).

### 3.2 Enrichment
The public data has **no prices**. We added an external reference table, `seeds/department_price_assumptions.csv` (a dbt seed), with an **illustrative** average unit price per department to demonstrate "total sale amount" and "customer spend over time" columns. These figures are clearly labelled as estimates; all headline insights use exact **units and orders**. Swapping in a real price feed only requires replacing the seed.

---

## 4. ELT pipeline — cleaning & validation steps

| Step | Where | What |
|---|---|---|
| Typed load | `load_bigquery.py` | Explicit BigQuery schema per file; header skipped; quoted product names with commas; zero bad rows allowed; row counts checked |
| Trim & standardise | `stg_products`, `stg_orders` | Trims 4 product names with stray spaces; lower-cases `eval_set` |
| De-duplicate | `stg_order_products` | `QUALIFY row_number()` on `(order_id, product_id)` |
| Union | `stg_order_products` | prior + train lines (same grain), `source_set` kept for lineage |
| Flag, don't drop | `stg_*` | 1,258 products in the source's "missing" department kept and flagged `is_uncategorised`; first-order NULL gaps kept and flagged `is_first_order`; 30-day capped gaps flagged `is_gap_capped` |
| Derive | `fct_orders`, `dim_customer` | basket size, reorder counts/rate, est. order value, running items & spend, tenure month, lifetime metrics, segment |

## 5. Data-quality testing

**89 automated checks**. On the full dataset they all pass, with 3 non-blocking warnings documented below (results from our full-data run; re-run with `run_pipeline.py` to refresh them on BigQuery).

- **60 dbt tests** run during `dbt build` (a failure stops downstream models):
  - generic: `unique`, `not_null`, `relationships` (every FK in both facts), `accepted_values` (`eval_set`, `order_dow`, segments)
  - 9 singular logic tests in `instacart_dbt/tests/`: no duplicate product per order; first order ⇔ NULL gap; gap within 0–30; no reorders on a first order; cart positions run 1..N; one latest order per customer; order lines reconcile to raw; header vs line totals reconcile; Kaggle "test" orders have no lines.
- **29-check expectation suite** (`quality/data_quality_checks.py`) across raw + core — completeness, uniqueness, validity, referential integrity and business-logic consistency. Writes [`reports/data_quality_report.md`](reports/data_quality_report.md) and a JSON for CI.
- **Negative tests** (`tests/test_pipeline.py`): a mocked BigQuery result with duplicate order IDs must fail the quality suite, and a load that comes back with missing rows must stop the loader — proving the checks actually fire.

Known data caveats surfaced (warnings, not errors): 4 product names with stray whitespace (fixed in staging); 1,258 products (2.5%) in the source's "missing" department (kept, flagged); 11.5% of order gaps sit at the 30-day cap ("30 or more").

## 6. Analysis — key findings
Full detail, code and charts: [`notebooks/instacart_analysis.ipynb`](notebooks/instacart_analysis.ipynb).

**Headline KPIs:** 206K customers · 3.42M orders · 33.8M items · 49.7K products · 10.1 items per basket · **59% of items are reorders** · median 7 days between orders.

| Chart | Finding |
|---|---|
| ![](reports/figures/08_segment_mix.png) | **A loyal core drives volume.** *Power Weekly Shoppers* are 13% of customers but buy **41%** of items; with *Loyal Regulars*, 37% of customers buy **70%**. Top 20% of customers = 59% of items. Basket size is ~10 in every segment → **value comes from frequency, not basket size**. |
| ![](reports/figures/02_orders_per_customer.png) | **Customers who stay, shop more.** Orders per active customer rise from 2.4 (month 2) to 3.4 (months 11–12); the reorder share rises from 26% to 81%. |
| ![](reports/figures/03_days_between_orders.png) | **Weekly habit + an at-risk tail.** Half of repeat orders come within 7 days (spike at exactly 7); 11.5% come after 30+ days. 65% of the *Lapsing/Monthly* segment's latest orders came after a 30+ day gap. |
| ![](reports/figures/05_top_products.png) | **Fresh food is the habit anchor.** Produce (29%) + dairy & eggs (17%) = 46% of units; 14 of the top-15 products are produce with 63–85% reorder rates. Organic = 31% of units and reorders more (64% vs 57%). |
| ![](reports/figures/04_order_heatmap.png) | **Demand is concentrated.** 74% of orders are placed 05:00–16:59, peaking 10:00–16:00; days 0–1 carry 35% of weekly orders. |
| ![](reports/figures/12_basket_pairs_cross_aisle.png) | **Explainable affinities.** Same-brand yogurt flavours (up to ~50× chance) and recipe sets — cilantro + jalapeño + green onion, tomatoes + black beans, milk + eggs. |

### Recommendations
1. **Protect & grow the loyal core** — loyalty tier / subscription for Power and Loyal segments.
2. **Manage to order frequency** — nudge fortnightly shoppers toward weekly (reminders, "buy again" lists built from first-in-cart items).
3. **Automated win-back** at day ~21 for the Lapsing segment (23% of customers).
4. **Operations** — staff shoppers and price delivery slots to the 10:00–16:00 / early-week peak; incentivise off-peak.
5. **Merchandising** — "complete the recipe" recommendations and multi-buy on same-brand variants; review ~6,700 long-tail products selling < 10 units.

## 7. Interactive dashboard (Streamlit)
`dashboard/app.py` is the interactive companion to the executive deck. Like the notebook, it reads only the warehouse **marts** through SQLAlchemy, so every number matches the deck. Headline figures are computed from the data, never typed in.

![Dashboard summary](docs/dashboard_summary.png)

| Tab | What it shows | Interactions |
|---|---|---|
| Summary | 6 KPI tiles, six headline findings, recommended actions with KPIs and owners | — |
| 1 · Customers | Share of customers vs share of items by segment; segment profiles; department mix per segment | Segment filter |
| 2 · Frequency | Orders per active customer and basket size by tenure month; spend over time per segment | Segment filter |
| 3 · Retention risk | Days-between-orders distribution; what-if win-back calculator | Slider: % of lapsing customers won back |
| 4 · Products | Top-N products with reorder rate, department share, reorder rate by cart position | Department filter, top-N, organic only |
| 5 · Timing | Day × hour heatmap | Orders or basket size |
| 6 · Basket | Product-pair lift (cross-aisle cross-sell vs same-aisle bundles) | Pair type, minimum pair orders |
| Data quality | Latest DQ results and the ingestion audit trail | — |

Six small marts were added for it: `mart_headline_kpis`, `mart_days_between_orders`, `mart_segment_spend_curve`, `mart_segment_department`, `mart_cart_position` and `mart_product_pairs`. Every chart has a "View data" panel with a CSV download. 

## 8. Orchestration
`orchestration/run_pipeline.py` runs **extract + load (CSV files → BigQuery) → dbt build in BigQuery (models + tests) → DQ suite → notebook refresh**. It is fail-fast and writes timestamped logs to `logs/`; `--skip-load` re-runs only the transform and checks.

GitHub Actions (`.github/workflows/pipeline.yml`) has two jobs:
- **test** runs on every push/PR. It runs the offline `pytest` suite: models compile to valid BigQuery SQL, the quality checks are valid BigQuery SQL, and the loader and quality suite are checked against a mocked BigQuery client using a committed 300-customer sample of the CSVs.
- **bigquery** runs nightly at 02:00 SGT and on demand. It runs `dbt build` and the DQ suite against BigQuery once the `GCP_PROJECT` variable and the `GCP_SA_KEY` secret are set.

Cron, Windows Task Scheduler and managed-GCP options (Cloud Composer, Cloud Scheduler, Cloud Run) are in `orchestration/schedule_examples.md`.

## 9. Limitations & risks
| Risk | Impact | Mitigation |
|---|---|---|
| No calendar dates | "Monthly" trends are tenure-based, not calendar months | Documented; timeline reconstructed transparently; real timestamps drop straight into `fct_orders` |
| No prices | $ figures are illustrative | Clearly labelled; KPIs use exact units/orders; seed is replaceable |
| Gaps capped at 30 days | Recency of lapsed customers under-stated | Flagged `is_gap_capped`; segment rules use ≥ 20 days, not exact recency |
| `order_dow` coding undocumented | Day names could be shifted | Assumption (0 = Sunday) stated wherever day names appear |
| BigQuery cost and access | Unexpected query bills; leaked credentials | Partitioned and clustered facts, dashboards on small marts, free load jobs; least-privilege service account, key kept out of git (GitHub secret / ADC) |
| Anonymised users | No demographics for segmentation | Behavioural segments only |

## 10. Repository structure
```
├── Data/                         # raw CSVs (git-ignored, ~700 MB)
├── ingestion/load_bigquery.py    # EL: 6 CSV files -> BigQuery raw (load jobs, explicit schema)
├── instacart_dbt/                # T: dbt project (BigQuery)
│   ├── macros/sql_helpers.sql    #   shared BigQuery SQL idioms
│   ├── models/staging/           #   views: clean & standardise
│   ├── models/core/              #   star schema: dim_* and fct_*
│   ├── models/marts/             #   analyst-ready aggregates
│   ├── seeds/                    #   price-assumption enrichment
│   └── tests/                    #   9 singular logic tests
├── quality/data_quality_checks.py
├── orchestration/                # run_pipeline.py + scheduling examples
├── notebooks/instacart_analysis.ipynb
├── src/                          # warehouse.py (SQLAlchemy), viz.py (charts)
├── dashboard/app.py              # Streamlit dashboard (+ .streamlit/config.toml theme)
├── reports/                      # figures/, data_quality_report.md
├── docs/architecture.drawio      # draw.io diagrams
├── tests/                        # offline pytest suite + 300-customer sample CSVs
└── .github/workflows/pipeline.yml
```

*Data: "The Instacart Online Grocery Shopping Dataset 2017" (Kaggle, Instacart Market Basket Analysis).*
