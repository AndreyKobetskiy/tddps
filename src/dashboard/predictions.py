"""Disk-backed lookup for prediction CSVs larger than a single report batch."""
from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from src.detection.detect import read_rows


@contextmanager
def prediction_index(path, observers, fields):
    if path is None:
        yield None
        return

    def records():
        for row in read_rows(path):
            oid = int(row["observer_id"])
            field = row["field"]
            if oid in observers and (not fields or field in fields):
                score = float(row["score"]) if row.get("score") else None
                yield oid, int(row["timestamp_ms"]), field, score, row.get("method", "")

    with TemporaryDirectory(prefix="tddps-predictions-") as directory:
        with closing(sqlite3.connect(Path(directory) / "predictions.sqlite")) as index:
            index.execute("""
                CREATE TABLE predictions (
                    observer INTEGER, timestamp INTEGER, field TEXT, score REAL, method TEXT,
                    PRIMARY KEY (observer, timestamp, field)
                ) WITHOUT ROWID
            """)
            with index:
                index.executemany("""
                    INSERT INTO predictions VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT (observer, timestamp, field) DO UPDATE SET
                        score = excluded.score, method = excluded.method
                    WHERE excluded.score IS NOT NULL
                      AND (predictions.score IS NULL OR excluded.score > predictions.score)
                """, records())

            def lookup(bounds):
                predictions = {}
                for oid, start, end in bounds:
                    rows = index.execute("""
                        SELECT timestamp, field, score, method FROM predictions
                        WHERE observer = ? AND timestamp BETWEEN ? AND ?
                    """, (oid, start, end))
                    predictions.update(((oid, ts, field), (score, method))
                                       for ts, field, score, method in rows)
                return predictions

            yield lookup
