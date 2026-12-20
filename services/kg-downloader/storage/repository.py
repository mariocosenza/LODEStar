import json
import re
from contextlib import closing
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import turso
from config import settings

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS datasets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL DEFAULT '',
    repo_or_id TEXT NOT NULL DEFAULT '',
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


def _normalize_key(source: Any, repo_or_id: Any) -> tuple[str, str]:
    return str(source or "").strip(), str(repo_or_id or "").strip()


def _fuzzy_score(query: str, target: str) -> float:
    q = query.strip().lower()
    t = target.strip().lower()
    if not q or not t:
        return 0.0
    if q == t:
        return 1.0
    if q in t:
        return 0.9 + 0.09 * (len(q) / len(t))

    best = SequenceMatcher(None, q, t).ratio()
    for token in re.split(r"[\s_\-./]+", t):
        if token:
            score = SequenceMatcher(None, q, token).ratio()
            if score > best:
                best = score
    return best


class KGStorageRepository:
    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = _resolve_db_path(db_path)
        self._init_db()

    def _init_db(self) -> None:
        with closing(turso.connect(self.db_path)) as con:
            with con:
                con.execute(CREATE_TABLE_SQL)
                con.execute(
                    """
                    DELETE FROM datasets
                    WHERE id NOT IN (
                        SELECT MAX(id)
                        FROM datasets
                        GROUP BY TRIM(COALESCE(source, '')), TRIM(COALESCE(repo_or_id, ''))
                    )
                    """
                )
                con.execute(
                    """
                    UPDATE datasets
                    SET source = TRIM(COALESCE(source, '')),
                        repo_or_id = TRIM(COALESCE(repo_or_id, ''))
                    WHERE source IS NULL
                       OR repo_or_id IS NULL
                       OR source != TRIM(source)
                       OR repo_or_id != TRIM(repo_or_id)
                    """
                )
                con.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS idx_datasets_source_repo "
                    "ON datasets(source, repo_or_id)"
                )

    def list_downloaded_kgs(self) -> list[tuple[Any, ...]]:
        """Returns metadata, escaped filename, and local path for all previously downloaded KGs."""
        with closing(turso.connect(self.db_path)) as con:
            cur = con.cursor()
            return cur.execute(
                """
                SELECT record_title, filename, sparql_url, local_path, is_downloaded
                FROM datasets
                WHERE is_downloaded = 1
                """
            ).fetchall()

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
            _normalize_key(src, repo_id): str(fname) if fname else None
            for src, repo_id, fname in rows
        }

        enriched: list[dict[str, Any]] = []
        seen_keys: set[tuple[str, str]] = set()
        for item in fetched_items:
            key = _normalize_key(item.get("source"), item.get("repo_or_id"))
            if key in seen_keys:
                continue
            seen_keys.add(key)

            already_downloaded = key in downloaded_map
            updated = dict(item)
            updated["source"], updated["repo_or_id"] = key
            updated["is_downloaded"] = already_downloaded
            updated["preselected"] = not already_downloaded
            if already_downloaded and downloaded_map[key]:
                updated["filename"] = downloaded_map[key]
            enriched.append(updated)

        return enriched

    def save_record(self, item: dict[str, Any], local_path: str) -> None:
        """Saves or updates a downloaded dataset record (including Windows-escaped filename and local_path) in storage."""
        source, repo_or_id = _normalize_key(item.get("source"), item.get("repo_or_id"))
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
                        source,
                        repo_or_id,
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

    def delete_by_id(self, record_id: int, delete_file: bool = True) -> bool | None:
        """Deletes a dataset record by ID and removes its physical file on disk. Returns True if a row was removed."""
        with closing(turso.connect(self.db_path)) as con:
            with con:
                row = con.execute(
                    "SELECT local_path FROM datasets WHERE id = ?",
                    (record_id,),
                ).fetchone()
                if row is None:
                    return False

                local_path: str | None = row[0]

                if delete_file and local_path:
                    still_referenced = con.execute(
                        "SELECT 1 FROM datasets WHERE local_path = ? AND id != ? LIMIT 1",
                        (local_path, record_id),
                    ).fetchone()
                    if not still_referenced:
                        file_path = Path(local_path).expanduser()
                        if file_path.is_file() or file_path.is_symlink():
                            file_path.unlink(missing_ok=True)

                cur = con.execute("DELETE FROM datasets WHERE id = ?", (record_id,))
                rowcount = cur.rowcount
                return isinstance(rowcount, int) and rowcount > 0
            return None

    def search_by_name(
        self,
        name: str,
        downloaded_only: bool = False,
        threshold: float = 0.6,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        """Fuzzy search across record_title, filename, and repo_or_id ranked by best match."""
        cleaned = name.strip()
        if not cleaned:
            return []

        sql = """
            SELECT
                id,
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
            FROM datasets
        """
        if downloaded_only:
            sql += " WHERE is_downloaded = 1"

        with closing(turso.connect(self.db_path)) as con:
            cur = con.cursor()
            rows = cur.execute(sql).fetchall()
            description = cur.description
            if not description:
                return []
            columns: list[str] = [str(col[0]) for col in description]

        scored_results: list[tuple[float, dict[str, Any]]] = []
        for row in rows:
            record: dict[str, Any] = dict(zip(columns, row))
            score = max(
                _fuzzy_score(cleaned, str(record.get("record_title") or "")),
                _fuzzy_score(cleaned, str(record.get("filename") or "")),
                _fuzzy_score(cleaned, str(record.get("repo_or_id") or "")),
            )
            if score < threshold:
                continue

            record["is_downloaded"] = bool(record["is_downloaded"])
            record["preselected"] = bool(record["preselected"])
            if record["downloads"] is not None:
                record["downloads"] = json.loads(record["downloads"])
            scored_results.append((score, record))

        scored_results.sort(
            key=lambda pair: (
                -pair[0],
                str(pair[1].get("record_title") or "").lower(),
                pair[1]["id"],
            )
        )

        results = [record for _, record in scored_results]
        return results[:limit] if limit is not None else results