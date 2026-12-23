"""DuckDB receives only analytical keys, dates, types and bounded labels."""
from pathlib import Path

import duckdb
import pandas as pd

from .quality import LABELS

SQL = Path(__file__).resolve().parents[2] / "sql"
COLUMNS = {
    "raw": ["kind"], "clean": ["kind", "day", "doc_id", "parent"], "tasks": ["doc_id", "kind"],
    "predictions": ["doc_id", "kind", *LABELS], "queue": ["doc_id"],
}
QUERIES = {
    "01_daily": ("clean",),
    "02_retention": ("raw", "clean"),
    "03_coverage": ("tasks", "predictions"),
    "04_labels": ("predictions",),
    "05_review": ("predictions", "queue"),
    "06_context": ("clean", "predictions", "queue"),
}


def aggregate(tables, labels_valid=True):
    output = {}
    with duckdb.connect(":memory:", config={"enable_external_access": "false"}) as db:
        for name, cols in COLUMNS.items():
            if name in tables:
                frame = pd.DataFrame([{c: row[c] for c in cols} for row in tables[name]],
                                     columns=cols, dtype="string")
                db.register(name, frame)
        for query, required in QUERIES.items():
            if not all(name in tables for name in required):
                continue
            if not labels_valid and query in ("04_labels", "05_review", "06_context"):
                continue
            cursor = db.execute((SQL / (query + ".sql")).read_text(encoding="utf-8"))
            names = [d[0] for d in cursor.description]
            output[query[3:]] = [dict(zip(names, row)) for row in cursor.fetchall()]
    return output
