"""Offline tests for the BigQuery pipeline - no GCP account needed.

They prove the pipeline is wired correctly and that every SQL statement we send to
BigQuery is valid BigQuery SQL. A live run needs GCP_PROJECT and credentials.

Run:  pytest -q        (also run by CI: .github/workflows/pipeline.yml)
"""
import csv
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
FIXTURES = REPO / "tests" / "fixtures"          # small sample of the 6 CSV files (~300 customers)
sys.path.insert(0, str(REPO))


def _fake_service_account(path):
    """A syntactically valid but useless service-account key, so dbt can start offline."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    path.write_text(json.dumps({"type": "service_account", "project_id": "demo-project", "private_key_id": "x",
                                "private_key": key, "client_email": "ci@demo-project.iam.gserviceaccount.com",
                                "client_id": "1", "token_uri": "https://oauth2.googleapis.com/token"}))
    return path


# ---------------------------------------------------------------- dbt
def test_dbt_models_compile_to_valid_bigquery_sql(tmp_path):
    """Every dbt model and test compiles, and the compiled SQL parses as BigQuery SQL."""
    import sqlglot
    env = {**os.environ, "GCP_PROJECT": "demo-project",
           "GOOGLE_APPLICATION_CREDENTIALS": str(_fake_service_account(tmp_path / "sa.json"))}
    project = REPO / "instacart_dbt"
    out = tmp_path / "target"
    r = subprocess.run([sys.executable, "-c", "from dbt.cli.main import cli; cli()", "compile",
                        "--project-dir", str(project), "--profiles-dir", str(project),
                        "--target-path", str(out), "--no-populate-cache"], env=env, cwd=project)
    assert r.returncode == 0, "dbt compile failed"
    files = list((out / "compiled").rglob("*.sql"))
    assert len(files) >= 70                                   # 19 models + 60 tests
    for f in files:
        sqlglot.parse_one(f.read_text(), read="bigquery").sql(
            dialect="bigquery", unsupported_level=sqlglot.ErrorLevel.RAISE)


# ---------------------------------------------------------------- data quality
def test_quality_checks_are_valid_bigquery_sql():
    import sqlglot
    from quality.data_quality_checks import CHECKS
    for c in CHECKS:
        sql = c.sql.format(raw="`demo-project`.raw", core="`demo-project`.core")
        sqlglot.parse_one(sql, read="bigquery").sql(dialect="bigquery", unsupported_level=sqlglot.ErrorLevel.RAISE)


def test_quality_suite_with_mocked_bigquery(monkeypatch):
    """The suite sends all 29 checks to BigQuery with real dataset names, and flags
    error checks with offending rows as blocking failures."""
    from quality import data_quality_checks as dq
    monkeypatch.setenv("GCP_PROJECT", "demo-project")
    sent = []

    def fake_query(sql):
        sent.append(sql)
        duplicate_orders = "count(*) - count(distinct order_id) from `demo-project`.raw.orders" in sql
        return mock.Mock(result=lambda: [[5 if duplicate_orders else 0]])    # inject 5 duplicate orders
    client = mock.MagicMock()
    client.query.side_effect = fake_query
    with mock.patch("google.cloud.bigquery.Client", return_value=client):
        checks = dq.run()
    assert len(sent) == len(dq.CHECKS) == 29
    assert all("{raw}" not in s and "{core}" not in s for s in sent)
    assert any("`demo-project`.raw.orders" in s for s in sent)
    failed = [c.name for c in checks if not c.passed and c.severity == "error"]
    assert failed == ["raw.orders order_id unique"]


# ---------------------------------------------------------------- loader
def test_bigquery_loader_with_mocked_client():
    """load_csvs() against a mocked BigQuery client: dataset + audit table created, one CSV
    load job per file with an explicit schema, row counts checked, one audit row each."""
    from ingestion import load_bigquery as lb
    expected = {table: lb.count_csv_rows(FIXTURES / f) for f, (table, _) in lb.SOURCES.items()}
    client = mock.MagicMock()
    client.get_table.side_effect = lambda tid: mock.Mock(num_rows=expected[tid.split(".")[-1]])
    with mock.patch("google.cloud.bigquery.Client", return_value=client):
        counts = lb.load_csvs(FIXTURES, lb.BQConfig(project="demo-project"))
    assert counts == expected
    assert client.create_dataset.called
    assert client.load_table_from_file.call_count == 6
    cfg = client.load_table_from_file.call_args_list[0].kwargs["job_config"]
    assert cfg.source_format == "CSV" and cfg.skip_leading_rows == 1 and cfg.schema   # explicit schema
    assert cfg.write_disposition == "WRITE_TRUNCATE"
    assert client.query.call_count == 6                                              # one audit insert per table


def test_loader_stops_when_rows_are_missing():
    """If BigQuery holds fewer rows than the file, the load must fail loudly."""
    import pytest
    from ingestion import load_bigquery as lb
    client = mock.MagicMock()
    client.get_table.return_value = mock.Mock(num_rows=1)
    with mock.patch("google.cloud.bigquery.Client", return_value=client), pytest.raises(ValueError):
        lb.load_csvs(FIXTURES, lb.BQConfig(project="demo-project"))


def test_csv_row_count_matches_csv_parser():
    """The fast row counter used for the completeness check agrees with Python's csv module."""
    from ingestion import load_bigquery as lb
    for f in lb.SOURCES:
        with open(FIXTURES / f, newline="") as fh:
            parsed = sum(1 for _ in csv.reader(fh)) - 1
        assert lb.count_csv_rows(FIXTURES / f) == parsed, f


def test_loader_schema_matches_fixture_headers():
    """The explicit schema lists exactly the columns in each CSV header, in order."""
    from ingestion import load_bigquery as lb
    for f, (_, cols) in lb.SOURCES.items():
        with open(FIXTURES / f, newline="") as fh:
            assert next(csv.reader(fh)) == list(cols), f
