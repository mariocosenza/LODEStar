from pathlib import Path
from typing import Any

from google.cloud import bigquery
import polars as pl

from config import settings
from harvesters.base import BaseRDFHarvester

MAX_BYTES_BILLED = 300 * 1024**3
DEFAULT_CACHE_PATH = Path("data/github_rdf_catalog.json")


class GitHubHarvester(BaseRDFHarvester):
    def __init__(
        self,
        source_name: str = "github",
        cache_path: Path = DEFAULT_CACHE_PATH,
    ) -> None:
        super().__init__(source_name)
        self.source_name = "GitHub"
        self.cache_path = cache_path

    def _download_catalog(self, force_refresh: bool = False) -> pl.DataFrame:
        """Loads the catalog from the local .json cache or runs the one-time BigQuery query."""
        if not force_refresh and self.cache_path.exists():
            print(f"Loading GitHub catalog from local cache: {self.cache_path}")
            return pl.read_json(self.cache_path)

        extensions = [f".{ext.lower().lstrip('.')}" for ext in settings.file_types if ext.strip()]
        ext_conditions = "\n            OR ".join(
            f"ENDS_WITH(LOWER(path), '{ext}')" for ext in extensions
        )

        query = rf"""
        WITH rdf_files AS (
          SELECT id, repo_name, path
          FROM `bigquery-public-data.github_repos.files`
          WHERE (
            {ext_conditions}
          )
          AND NOT REGEXP_CONTAINS(LOWER(path), r'(lv2|manifest\.ttl)')
        )
        SELECT
          f.repo_name AS repo_name,
          CONCAT('https://github.com/', f.repo_name) AS repo_url,
          ARRAY_AGG(f.path ORDER BY c.size DESC LIMIT 25) AS file_paths,
          SUM(c.size) AS total_bytes
        FROM rdf_files AS f
        INNER JOIN (
          SELECT id, size
          FROM `bigquery-public-data.github_repos.contents`
          WHERE size > 0
        ) AS c
          ON f.id = c.id
        GROUP BY f.repo_name
        ORDER BY total_bytes DESC
        """
        project = (
            settings.gcp_project_id
            if settings.gcp_project_id and settings.gcp_project_id != "your-gcp-project-id"
            else None
        )
        client = bigquery.Client(project=project)
        job_config = bigquery.QueryJobConfig(maximum_bytes_billed=MAX_BYTES_BILLED)

        query_job = client.query(query, job_config=job_config)
        rows = query_job.result()

        raw_billed: Any = query_job.total_bytes_billed
        billed_bytes = raw_billed if isinstance(raw_billed, int) else 0
        billed_gb: float = billed_bytes / (1024**3)
        print(f"BigQuery scanned/billed: {billed_gb:.3f} GB")

        df = pl.from_arrow(rows.to_arrow())
        if not isinstance(df, pl.DataFrame):
            raise TypeError(f"Expected pl.DataFrame from Arrow table, got {type(df).__name__}")

        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        df.write_json(self.cache_path)
        print(f"Catalog saved to cache: {self.cache_path} ({df.height} repos)")
        return df

    def _build_download_entries(self, row: dict[str, Any]) -> list[dict[str, str]]:
        """Builds raw.githubusercontent.com download entries for each RDF file in the repo."""
        repo_url = str(row.get("repo_url") or "").rstrip("/")
        repo_slug = str(row.get("repo_name") or repo_url.removeprefix("https://github.com/"))
        raw_paths = row.get("file_paths")

        if isinstance(raw_paths, list) and raw_paths:
            entries: list[dict[str, str]] = []
            for rel_path in raw_paths:
                rel_str = str(rel_path).lstrip("/")
                safe_name = self.sanitize_windows_filename(
                    f"{repo_slug.replace('/', '__')}__{Path(rel_str).name}"
                )
                entries.append({
                    "source_name": safe_name,
                    "url": f"https://raw.githubusercontent.com/{repo_slug}/HEAD/{rel_str}",
                })
            return entries

        fallback_name = self.sanitize_windows_filename(f"{repo_slug.replace('/', '__')}.tar.gz")
        return [{"source_name": fallback_name, "url": repo_url}]

    def _process_catalog(self, catalog: pl.DataFrame | dict[str, Any]) -> pl.DataFrame:
        """Processes the raw GitHub catalog and returns a standardized Polars DataFrame."""
        raw_df = catalog if isinstance(catalog, pl.DataFrame) else pl.DataFrame(catalog)
        if raw_df.is_empty():
            return pl.DataFrame(schema=self.SCHEMA)

        seen_titles: set[str] = set()
        records: list[dict[str, Any]] = []

        for raw_row in raw_df.to_dicts():
            repo_url = str(raw_row.get("repo_url") or "").rstrip("/")
            repo_slug = str(
                raw_row.get("repo_name") or repo_url.removeprefix("https://github.com/")
            ).strip("/")
            repo_title = repo_slug.split("/")[-1] if repo_slug else "github_repo"

            if repo_title in seen_titles:
                continue
            seen_titles.add(repo_title)

            downloads = self._build_download_entries(raw_row)
            total_bytes = int(raw_row.get("total_bytes") or 0)
            first_filename = downloads[0]["source_name"] if len(downloads) == 1 else None
            access_type = "file" if "file_paths" in raw_row and raw_row["file_paths"] else "repository"

            records.append({
                "source": self.source_name,
                "repo_or_id": repo_slug,
                "record_title": repo_title,
                "domain": None,
                "description": None,
                "filename": first_filename,
                "downloads": downloads,
                "sparql_url": None,
                "access_type": access_type,
                "rdf_format": None,
                "size_bytes": total_bytes,
                "size_mb": round(total_bytes / 1_048_576, 2),
                "is_downloaded": False,
                "preselected": True,
            })

            if len(records) >= settings.github_limit:
                break

        if not records:
            return pl.DataFrame(schema=self.SCHEMA)

        return pl.DataFrame(records, schema=self.SCHEMA)

    def fetch_df(self, force_refresh: bool = False) -> pl.DataFrame:
        """Returns the standardized DataFrame using the local JSON cache if available."""
        raw_catalog = self._download_catalog(force_refresh=force_refresh)
        return self._process_catalog(raw_catalog)

    def force_redownload(self) -> pl.DataFrame:
        """Forces a re-download from BigQuery, ignoring and overwriting the local JSON cache."""
        return self.fetch_df(force_refresh=True)