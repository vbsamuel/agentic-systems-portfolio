"""CSV catalog-to-channel workflow with durable issue registry and explicit closure."""

import csv
import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

from .catalog import report


def csv_records(path: str | Path) -> list[dict[str, Any]]:
    """Read a UTF-8 catalog export and require the sku column."""
    with open(path, newline="", encoding="utf-8-sig") as fp:
        reader = csv.DictReader(fp)
        if not reader.fieldnames or "sku" not in reader.fieldnames:
            raise ValueError("CSV requires sku header")
        return list(reader)


class Cases:
    """Track catalog discrepancies and reviewer resolutions in SQLite."""

    def __init__(self, database: str | Path) -> None:
        """Open the case registry and create the schema if absent."""
        self.db = sqlite3.connect(database)
        self.db.execute("""CREATE TABLE IF NOT EXISTS cases(
            fingerprint TEXT PRIMARY KEY, sku TEXT NOT NULL, field TEXT NOT NULL,
            expected TEXT, observed TEXT, severity TEXT NOT NULL,
            status TEXT NOT NULL, reviewer TEXT, note TEXT)""")
        self.db.commit()

    def ingest(
        self, catalog_path: str | Path, channel_path: str | Path
    ) -> dict[str, Any]:
        """Record new discrepancy fingerprints and report all open cases."""
        output = report(csv_records(catalog_path), csv_records(channel_path))
        with self.db:
            for finding in output["findings"]:
                raw = json.dumps(
                    {
                        key: finding[key]
                        for key in ("sku", "field", "expected", "observed")
                    },
                    sort_keys=True,
                )
                fingerprint = hashlib.sha256(raw.encode()).hexdigest()
                self.db.execute(
                    """INSERT OR IGNORE INTO cases
                   (fingerprint,sku,field,expected,observed,severity,status)
                   VALUES(?,?,?,?,?,?,?)""",
                    (
                        fingerprint,
                        finding["sku"],
                        finding["field"],
                        str(finding["expected"]),
                        str(finding["observed"]),
                        finding["severity"],
                        "OPEN",
                    ),
                )
        output["open_cases"] = self.db.execute(
            "SELECT COUNT(*) FROM cases WHERE status='OPEN'"
        ).fetchone()[0]
        return output

    def resolve(
        self,
        fingerprint: str,
        reviewer: str,
        note: str,
        catalog_path: str | Path,
        channel_path: str | Path,
    ) -> None:
        """Close an open case only after rereading both exports and checking its field."""
        if not reviewer.strip() or not note.strip():
            raise ValueError("reviewer and rationale required")
        row = self.db.execute(
            "SELECT sku,field,expected,observed,status FROM cases WHERE fingerprint=?",
            (fingerprint,),
        ).fetchone()
        if not row or row[-1] != "OPEN":
            raise ValueError("unknown or closed discrepancy")
        live = report(csv_records(catalog_path), csv_records(channel_path))
        if any(x["sku"] == row[0] and x["field"] == row[1] for x in live["findings"]):
            raise ValueError("live discrepancy remains; cannot close")
        with self.db:
            self.db.execute(
                """UPDATE cases SET status='RESOLVED',
              reviewer=?,note=? WHERE fingerprint=?""",
                (reviewer, note, fingerprint),
            )
