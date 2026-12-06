from contextlib import closing
import turso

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
    is_downloaded INTEGER NOT NULL DEFAULT 0 CHECK (is_downloaded IN (0, 1)),
    preselected INTEGER NOT NULL DEFAULT 0 CHECK (preselected IN (0, 1))
);
"""

connection = turso.connect("local_app.db")
connection.execute(CREATE_TABLE_SQL)
connection.commit()
connection.close()

class KGStorageRepository:
    def list_downloaded_kgs(self):
        """Returns metadata and local paths for all previously downloaded KGs."""
        with(closing(turso.connect("local_app.db")) as con):
             with con:
                cur = con.cursor()
                rows = cur.execute("SELECT record_title, sparql_url, is_downloaded FROM datasets").fetchall()
                return rows

    def mark_downloaded_status(self, fetched_items: list[dict]) -> list[dict]:
        """Enriches fetched items with `is_downloaded` and default `preselected` flags."""
        pass

    def save_record(self, item: dict, local_path: str) -> None:
        """Saves or updates a downloaded dataset record in storage."""
        pass