"""Thin data-access layer: the one place that knows how to reach the warehouse.

Analysts call `query("select ...")` and get a pandas DataFrame back. It connects to
Google BigQuery through SQLAlchemy (the sqlalchemy-bigquery dialect):

    GCP_PROJECT        your Google Cloud project id               (required)
    BQ_LOCATION        dataset location, default asia-southeast1  (Singapore)
    BQ_DATASET_PREFIX  optional dataset prefix, e.g. instacart_

Credentials come from GOOGLE_APPLICATION_CREDENTIALS (a service-account key) or from
`gcloud auth application-default login`. Table names are written as layer.table
(raw., core., marts.); these are BigQuery datasets in GCP_PROJECT.
"""
from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

REPO_ROOT = Path(__file__).resolve().parents[1]
GCP_PROJECT = os.getenv("GCP_PROJECT", "")
BQ_LOCATION = os.getenv("BQ_LOCATION", "asia-southeast1")
BQ_PREFIX = os.getenv("BQ_DATASET_PREFIX", "")


def describe() -> str:
    """Human-readable name of the warehouse (for notebook / dashboard captions)."""
    return f"BigQuery project {GCP_PROJECT or '(GCP_PROJECT not set)'} ({BQ_LOCATION})"


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    if not GCP_PROJECT:
        raise RuntimeError("Set GCP_PROJECT to your Google Cloud project id (see README, Quick start).")
    return create_engine(f"bigquery://{GCP_PROJECT}", location=BQ_LOCATION)


def _qualify(sql: str) -> str:
    """Add the optional dataset prefix to raw./staging./core./marts./reference. table references."""
    if BQ_PREFIX:
        sql = re.sub(r"\b(raw|staging|core|marts|reference)\.", rf"{BQ_PREFIX}\1.", sql)
    return sql


def query(sql: str, **params) -> pd.DataFrame:
    with get_engine().connect() as conn:
        return pd.read_sql(text(_qualify(sql)), conn, params=params)


def list_tables() -> pd.DataFrame:
    """Tables per warehouse layer with row counts (layer, table_name, rows)."""
    frames = [query(f"select '{layer}' as layer, table_id as table_name, row_count as `rows` "
                    f"from {layer}.__TABLES__")
              for layer in ["raw", "reference", "core", "marts"]]
    return pd.concat(frames, ignore_index=True)
