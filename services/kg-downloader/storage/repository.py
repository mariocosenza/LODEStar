import turso
import json
from contextlib import closing
from typing import Any
from config import settings

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS datasets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT,
    repo_or_id TEXT,
    record_title TEXT,
    domain TEXT,
    description TEXT,
    filename TEXT,
    downloads TEXT CHECK (downloads IS NULL OR json_valid(downloads)),
    sparql_url TEXT,
    access_type TEXT,
    rdf_format TEXT,
    size_bytes INTEGER,
    size_mb REAL,
    local_path TEXT,
    is_downloaded INTEGER NOT NULL DEFAULT 0 CHECK (is_downloaded IN (0, 1)),
    preselected INTEGER NOT NULL DEFAULT 1 CHECK (preselected IN (0, 1)),
    UNIQUE(source, repo_or_id)
);
"""


def _resolve_db_path(database_url: str | None = None) -> str:
    raw_url = database_url or settings.database_url
    if raw_url.startswith("sqlite:///"):
        return raw_url.removeprefix("sqlite:///")
    return raw_url


class KGStorageRepository:
    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = _resolve_db_path(db_path)
        self._init_db()

    def _init_db(self) -> None:
        with closing(turso.connect(self.db_path)) as con:
            with con:
                con.execute(CREATE_TABLE_SQL)
                con.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS idx_datasets_source_repo "
                    "ON datasets(source, repo_or_id)"
                )

    def list_downloaded_kgs(self) -> list[tuple[Any, ...]]:
        """Returns metadata, escaped filename, and local path for all previously downloaded KGs."""
        with closing(turso.connect(self.db_path)) as con:
            cur = con.cursor()
            rows = cur.execute(
                """
                SELECT record_title, filename, sparql_url, local_path, is_downloaded
                FROM datasets
                WHERE is_downloaded = 1
                """
            ).fetchall()
            return rows

    def mark_downloaded_status(self, fetched_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Sets `preselected=True` if not downloaded yet; otherwise marks `is_downloaded=True` and `preselected=False`."""
        if not fetched_items:
            return []

        with closing(turso.connect(self.db_path)) as con:
            cur = con.cursor()
            rows = cur.execute(
                "SELECT source, repo_or_id, filename FROM datasets WHERE is_downloaded = 1"
            ).fetchall()

        downloaded_map: dict[tuple[str, str], str | None] = {
            (str(src or ""), str(repo_id or "")): (str(fname) if fname else None)
            for src, repo_id, fname in rows
        }

        enriched: list[dict[str, Any]] = []
        for item in fetched_items:
            key = (str(item.get("source") or ""), str(item.get("repo_or_id") or ""))
            already_downloaded = key in downloaded_map
            updated = dict(item)
            updated["is_downloaded"] = already_downloaded
            updated["preselected"] = not already_downloaded
            if already_downloaded and downloaded_map[key]:
                updated["filename"] = downloaded_map[key]
            enriched.append(updated)

        return enriched

    def save_record(self, item: dict[str, Any], local_path: str) -> None:
        """Saves or updates a downloaded dataset record (including Windows-escaped filename and local_path) in storage."""
        raw_downloads = item.get("downloads")
        downloads_json = json.dumps(raw_downloads) if raw_downloads is not None else None

        with closing(turso.connect(self.db_path)) as con:
            with con:
                con.execute(
                    """
                    INSERT INTO datasets (
                        source,
                        repo_or_id,
                        record_title,
                        domain,
                        description,
                        filename,
                        downloads,
                        sparql_url,
                        access_type,
                        rdf_format,
                        size_bytes,
                        size_mb,
                        local_path,
                        is_downloaded,
                        preselected
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0)
                    ON CONFLICT(source, repo_or_id) DO UPDATE SET
                        record_title = excluded.record_title,
                        domain = excluded.domain,
                        description = excluded.description,
                        filename = excluded.filename,
                        downloads = excluded.downloads,
                        sparql_url = excluded.sparql_url,
                        access_type = excluded.access_type,
                        rdf_format = excluded.rdf_format,
                        size_bytes = excluded.size_bytes,
                        size_mb = excluded.size_mb,
                        local_path = excluded.local_path,
                        is_downloaded = 1,
                        preselected = 0
                    """,
                    (
                        item.get("source"),
                        item.get("repo_or_id"),
                        item.get("record_title"),
                        item.get("domain"),
                        item.get("description"),
                        item.get("filename"),
                        downloads_json,
                        item.get("sparql_url"),
                        item.get("access_type"),
                        item.get("rdf_format"),
                        item.get("size_bytes"),
                        item.get("size_mb"),
                        local_path,
                    ),
                )