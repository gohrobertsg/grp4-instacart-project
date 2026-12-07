"""
Pipeline orchestrator - runs the whole ELT flow on Google BigQuery, in order, and stops
at the first failure (so bad data never reaches the analysis layer).

    1. extract + load   6 CSV files -> BigQuery dataset `raw` (load jobs)   (ingestion/load_bigquery.py)
    2. transform + test dbt build: raw -> staging -> core (star schema) -> marts, with 60 tests
    3. quality          29-check data-quality suite on BigQuery -> reports/
    4. analyse          refresh notebooks/instacart_analysis.ipynb

Usage (after `gcloud auth application-default login` and setting GCP_PROJECT)
    python orchestration/run_pipeline.py
    python orchestration/run_pipeline.py --skip-load        # data already in raw: transform + test only
    python orchestration/run_pipeline.py --skip-notebook

Scheduling: .github/workflows/pipeline.yml (tests + nightly BigQuery build) and orchestration/schedule_examples.md.
"""
from __future__ import annotations

import argparse
import logging
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

log = logging.getLogger("pipeline")


def step(name: str):
    def deco(fn):
        def wrapper(*a, **kw):
            log.info("==== STEP %s: start", name)
            t0 = time.time()
            fn(*a, **kw)
            log.info("==== STEP %s: OK (%.1fs)", name, time.time() - t0)
        return wrapper
    return deco


@step("1/4 extract + load")
def run_load(data_dir: Path) -> None:
    from ingestion.load_bigquery import run as load_bq
    load_bq(data_dir)                                      # CSV files -> BigQuery raw


@step("2/4 transform + dbt tests")
def run_dbt() -> None:
    # dbt runs in its own process; a failing model or test returns a non-zero exit code.
    project = REPO_ROOT / "instacart_dbt"
    cmd = [sys.executable, "-c", "from dbt.cli.main import cli; cli()",
           "build", "--project-dir", str(project), "--profiles-dir", str(project)]
    if subprocess.run(cmd, cwd=project).returncode != 0:
        raise RuntimeError("dbt build failed (model error or failing test) - see instacart_dbt/logs/dbt.log")


@step("3/4 data quality")
def run_quality() -> None:
    from quality.data_quality_checks import run, write_reports
    checks = run()
    write_reports(checks, Path(os.getenv("REPORTS_DIR", REPO_ROOT / "reports")))
    blocking = [c.name for c in checks if not c.passed and c.severity == "error"]
    warns = [c.name for c in checks if not c.passed and c.severity == "warn"]
    log.info("DQ: %d checks, %d warnings, %d blocking", len(checks), len(warns), len(blocking))
    if blocking:
        raise RuntimeError(f"Blocking data-quality failures: {blocking}")


@step("4/4 refresh analysis notebook")
def run_notebook() -> None:
    nb = REPO_ROOT / "notebooks" / "instacart_analysis.ipynb"
    subprocess.run([sys.executable, "-m", "jupyter", "nbconvert", "--to", "notebook", "--execute",
                    "--inplace", "--ExecutePreprocessor.timeout=1200", str(nb)],
                   check=True, cwd=nb.parent)


def main() -> int:
    p = argparse.ArgumentParser(description="Run the Instacart ELT pipeline on BigQuery")
    p.add_argument("--data-dir", type=Path, default=REPO_ROOT / "Data", help="folder with the 6 CSV files")
    p.add_argument("--skip-load", action="store_true", help="skip step 1 (raw tables already loaded)")
    p.add_argument("--skip-notebook", action="store_true", help="skip step 4")
    a = p.parse_args()

    if not os.getenv("GCP_PROJECT"):
        print("GCP_PROJECT is not set. Set it to your Google Cloud project id and log in with "
              "`gcloud auth application-default login` (see README).", file=sys.stderr)
        return 2
    (REPO_ROOT / "logs").mkdir(exist_ok=True)
    logfile = REPO_ROOT / "logs" / f"pipeline_{datetime.now():%Y%m%d_%H%M%S}.log"
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler(logfile)])
    t0 = time.time()
    try:
        if not a.skip_load:
            run_load(a.data_dir.resolve())
        run_dbt()
        run_quality()
        if not a.skip_notebook:
            run_notebook()
    except Exception as exc:
        log.error("PIPELINE FAILED: %s", exc)
        return 1
    log.info("PIPELINE SUCCEEDED in %.1fs  (project: %s, log: %s)", time.time() - t0, os.getenv("GCP_PROJECT"), logfile)
    return 0


if __name__ == "__main__":
    sys.exit(main())
