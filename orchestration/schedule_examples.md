# Scheduling the pipeline

The orchestrator is a single idempotent command, so any scheduler can run it. It exits
non-zero on failure (load error, failing dbt test or blocking data-quality check), which
is what schedulers use to raise alerts.

```bash
python orchestration/run_pipeline.py                       # load CSVs -> dbt build -> DQ -> notebook
python orchestration/run_pipeline.py --skip-load           # data already loaded: transform + test only
```

## GitHub Actions (built in)
`.github/workflows/pipeline.yml`
- **test** job: every push and pull request. Runs the offline pytest suite (dbt compiles to
  valid BigQuery SQL; loader and quality suite against a mocked BigQuery client).
- **bigquery** job: nightly at 02:00 SGT and on manual runs. Runs `dbt build` and the
  data-quality suite against BigQuery. To enable it, add the repository variable
  `GCP_PROJECT` and the secret `GCP_SA_KEY` (a service-account JSON key with the
  *BigQuery Data Editor* and *BigQuery Job User* roles).

## Loading new source files
Raw files are not stored in git, so the load step runs where the files are:
```bash
python ingestion/load_bigquery.py            # 6 CSV files -> BigQuery raw
```
### cron (Linux/macOS), daily at 01:30
```cron
30 1 * * * cd /path/to/repo && .venv/bin/python orchestration/run_pipeline.py >> logs/cron.log 2>&1
```
### Windows Task Scheduler, daily at 01:30
```bat
schtasks /Create /SC DAILY /ST 01:30 /TN "InstacartPipeline" ^
  /TR "cmd /c cd /d C:\path\to\repo && .venv\Scripts\python.exe orchestration\run_pipeline.py"
```

## Fully managed on GCP (next step)
| Today | Managed equivalent on GCP |
|---|---|
| `run_pipeline.py` sequential steps | Cloud Composer (Airflow) DAG, or Cloud Workflows, with the same 4 tasks, retries and alerting |
| cron / GitHub Actions trigger | Cloud Scheduler |
| `load_bigquery.py` on a laptop | Cloud Run job, or a BigQuery Data Transfer from Cloud Storage, triggered when new files arrive |
| dbt on a runner | dbt Cloud, or Dataform (BigQuery-native) |
