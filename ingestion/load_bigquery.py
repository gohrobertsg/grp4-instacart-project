"""
Extract + Load: the 6 Instacart CSV files -> Google BigQuery (the "EL" of our ELT).

    Data/*.csv  --(BigQuery load jobs)-->  dataset `raw` in your GCP project (one table per file)

Each table is loaded straight from the CSV file on disk with:
  * an explicit schema (column names + types), so BigQuery never has to guess types,
  * WRITE_TRUNCATE, so a reload replaces the table instead of duplicating rows,
  * a row-count check: rows in BigQuery must equal data rows in the CSV file,
  * an audit row in raw._load_audit (table, file, row count, seconds, time loaded).

No business logic happens here: `raw` keeps the data exactly as delivered (our Bronze layer).
All cleaning and modelling happens later, inside BigQuery, with dbt.

Configuration (environment variables)
  GCP_PROJECT        your Google Cloud project id                    (required)
  BQ_LOCATION        dataset location, default asia-southeast1 (Singapore)
  BQ_DATASET_PREFIX  optional dataset prefix, e.g. "instacart_"
  GOOGLE_APPLICATION_CREDENTIALS  path to a service-account key file, or run
                     `gcloud auth application-default login` once instead

Usage
  python ingestion/load_bigquery.py                     # load all 6 CSVs from ./Data
  python ingestion/load_bigquery.py --data-dir <folder> # load from another folder
  python ingestion/load_bigquery.py --dry-run           # show what would be loaded; touch nothing in GCP
"""
from __future__ import annotations

import argparse
import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger("load_bigquery")

# The 6 source files: file name -> (BigQuery table name, {column: BigQuery type})
SOURCES: dict[str, tuple[str, dict[str, str]]] = {
    "aisles.csv": ("aisles", {"aisle_id": "INT64", "aisle": "STRING"}),
    "departments.csv": ("departments", {"department_id": "INT64", "department": "STRING"}),
    "products.csv": ("products", {"product_id": "INT64", "product_name": "STRING",
                                  "aisle_id": "INT64", "department_id": "INT64"}),
    "orders.csv": ("orders", {"order_id": "INT64", "user_id": "INT64", "eval_set": "STRING",
                              "order_number": "INT64", "order_dow": "INT64",
                              "order_hour_of_day": "INT64", "days_since_prior_order": "FLOAT64"}),
    "order_products__prior.csv": ("order_products_prior", {"order_id": "INT64", "product_id": "INT64",
                                                           "add_to_cart_order": "INT64", "reordered": "INT64"}),
    "order_products__train.csv": ("order_products_train", {"order_id": "INT64", "product_id": "INT64",
                                                           "add_to_cart_order": "INT64", "reordered": "INT64"}),
}


@dataclass
class BQConfig:
    project: str
    location: str = "asia-southeast1"
    prefix: str = ""

    @property
    def raw_dataset(self) -> str:
        return f"{self.prefix}raw"

    @classmethod
    def from_env(cls, require_project: bool = True) -> "BQConfig":
        project = os.getenv("GCP_PROJECT", "")
        if require_project and not project:
            raise RuntimeError("Set GCP_PROJECT to your Google Cloud project id.")
        return cls(project=project or "your-gcp-project-id",
                   location=os.getenv("BQ_LOCATION", "asia-southeast1"),
                   prefix=os.getenv("BQ_DATASET_PREFIX", ""))


def count_csv_rows(path: Path) -> int:
    """Data rows in a CSV file (lines minus the header). Instacart fields contain no line breaks."""
    with open(path, "rb") as fh:
        lines = sum(chunk.count(b"\n") for chunk in iter(lambda: fh.read(1 << 20), b""))
        fh.seek(-1, os.SEEK_END)
        if fh.read(1) != b"\n":       # last line without a trailing newline
            lines += 1
    return lines - 1


def bq_schema(columns: dict[str, str]):
    from google.cloud import bigquery
    return [bigquery.SchemaField(name, typ, mode="NULLABLE") for name, typ in columns.items()]


def load_csvs(data_dir: Path, cfg: BQConfig) -> dict[str, int]:
    """Load every CSV in SOURCES into BigQuery `raw` and return {table: rows}."""
    from google.cloud import bigquery
    client = bigquery.Client(project=cfg.project, location=cfg.location)

    # 1. the raw dataset and the audit table (created once, reused afterwards)
    ds = bigquery.Dataset(f"{cfg.project}.{cfg.raw_dataset}")
    ds.location = cfg.location
    ds.description = "Instacart raw layer (Bronze): the 6 source CSV files, loaded as delivered"
    client.create_dataset(ds, exists_ok=True)
    audit_id = f"{cfg.project}.{cfg.raw_dataset}._load_audit"
    client.create_table(bigquery.Table(audit_id, schema=[
        bigquery.SchemaField("table_name", "STRING"), bigquery.SchemaField("source_file", "STRING"),
        bigquery.SchemaField("row_count", "INT64"), bigquery.SchemaField("seconds", "FLOAT64"),
        bigquery.SchemaField("loaded_at", "TIMESTAMP")]), exists_ok=True)

    # 2. one load job per CSV file
    counts: dict[str, int] = {}
    for file_name, (table, columns) in SOURCES.items():
        path = data_dir / file_name
        if not path.exists():
            raise FileNotFoundError(f"Missing source file: {path}")
        t0 = time.time()
        table_id = f"{cfg.project}.{cfg.raw_dataset}.{table}"
        job_config = bigquery.LoadJobConfig(
            source_format=bigquery.SourceFormat.CSV,
            skip_leading_rows=1,                       # header row
            schema=bq_schema(columns),                 # explicit types, no autodetect
            write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
            quote_character='"',                       # product names can contain commas
            allow_quoted_newlines=False,
            max_bad_records=0,                         # any unparseable row fails the load
            labels={"pipeline": "instacart"},
        )
        with open(path, "rb") as fh:
            client.load_table_from_file(fh, table_id, job_config=job_config).result()  # waits; raises on error

        # 3. completeness check: BigQuery must hold every data row of the file
        n = client.get_table(table_id).num_rows
        expected = count_csv_rows(path)
        if n != expected:
            raise ValueError(f"{table_id}: loaded {n:,} rows but {file_name} has {expected:,}")
        secs = round(time.time() - t0, 1)

        # 4. audit trail
        client.query(
            f"insert into `{audit_id}` values (@t, @f, @n, @s, current_timestamp())",
            job_config=bigquery.QueryJobConfig(query_parameters=[
                bigquery.ScalarQueryParameter("t", "STRING", table),
                bigquery.ScalarQueryParameter("f", "STRING", file_name),
                bigquery.ScalarQueryParameter("n", "INT64", n),
                bigquery.ScalarQueryParameter("s", "FLOAT64", secs)]),
        ).result()
        counts[table] = n
        log.info("loaded %-42s %12s rows in %5.1fs", table_id, f"{n:,}", secs)
    return counts


def run(data_dir: Path, dry_run: bool = False) -> dict[str, int]:
    cfg = BQConfig.from_env(require_project=not dry_run)
    if dry_run:
        for file_name, (table, columns) in SOURCES.items():
            path = data_dir / file_name
            rows = count_csv_rows(path) if path.exists() else None
            log.info("PLAN %s -> %s.%s.%s  (%s rows; schema %s)", file_name, cfg.project, cfg.raw_dataset,
                     table, f"{rows:,}" if rows is not None else "file missing",
                     ", ".join(f"{c} {t}" for c, t in columns.items()))
        return {}
    return load_csvs(data_dir, cfg)


def main() -> None:
    p = argparse.ArgumentParser(description="Load the Instacart CSV files into BigQuery (dataset raw)")
    p.add_argument("--data-dir", type=Path, default=REPO_ROOT / "Data", help="folder with the 6 CSV files")
    p.add_argument("--dry-run", action="store_true", help="show the load plan without calling GCP")
    a = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run(a.data_dir, a.dry_run)


if __name__ == "__main__":
    main()
