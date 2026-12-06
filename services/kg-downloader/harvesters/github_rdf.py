from pathlib import Path
import polars as pl
from google.cloud import bigquery
from harvesters.base import BaseRDFHarvester

MAX_BYTES_BILLED = 300 * 1024**3  # Tetto di sicurezza 300 GB (~275 GB effettivi su files + contents)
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
        """Carica il catalogo dalla cache .json locale o esegue la query BigQuery una tantum."""
        if not force_refresh and self.cache_path.exists():
            print(f"Caricamento catalogo GitHub dalla cache locale: {self.cache_path}")
            return pl.read_json(self.cache_path)

        query = rf"""
        WITH rdf_files AS (
          SELECT id, repo_name
          FROM `bigquery-public-data.github_repos.files`
          WHERE (
            ENDS_WITH(LOWER(path), '.ttl')
            OR ENDS_WITH(LOWER(path), '.nq')
            OR ENDS_WITH(LOWER(path), '.trig')
          )
          AND NOT REGEXP_CONTAINS(LOWER(path), r'(lv2|manifest\.ttl)')
        )
        SELECT
          CONCAT('https://github.com/', f.repo_name) AS repo_url,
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
        client = bigquery.Client()
        job_config = bigquery.QueryJobConfig(maximum_bytes_billed=MAX_BYTES_BILLED)

        query_job = client.query(query, job_config=job_config)
        rows = query_job.result()

        billed_gb = (query_job.total_bytes_billed or 0) / (1024**3)
        print(f"BigQuery scanned/billed: {billed_gb:.3f} GB")

        df = pl.from_arrow(rows.to_arrow())
        if not isinstance(df, pl.DataFrame):
            raise TypeError(f"Expected pl.DataFrame from Arrow table, got {type(df)}")

        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        df.write_json(self.cache_path)
        print(f"Catalogo salvato in cache: {self.cache_path} ({df.height} repo)")
        return df

    def _process_catalog(self, catalog: pl.DataFrame | dict) -> pl.DataFrame:
        """Processes the raw GitHub catalog and returns a standardized Polars DataFrame."""
        raw_df = catalog if isinstance(catalog, pl.DataFrame) else pl.DataFrame(catalog)

        if raw_df.is_empty():
            return pl.DataFrame(schema=self.SCHEMA)

        repo_slug = pl.col("repo_url").str.strip_prefix("https://github.com/").str.strip_suffix("/")
        repo_title = repo_slug.str.split("/").list.last()

        return (
            raw_df.select(
                pl.lit(self.source_name).cast(pl.Utf8).alias("source"),
                repo_slug.cast(pl.Utf8).alias("repo_or_id"),
                repo_title.cast(pl.Utf8).alias("record_title"),
                pl.lit(None, dtype=pl.Utf8).alias("domain"),
                pl.lit(None, dtype=pl.Utf8).alias("description"),
                pl.lit(None, dtype=pl.Utf8).alias("filename"),
                pl.concat_list(
                    pl.struct(
                        pl.lit(self.source_name).cast(pl.Utf8).alias("source_name"),
                        pl.col("repo_url").cast(pl.Utf8).alias("url"),
                    )
                ).alias("downloads"),
                pl.lit(None, dtype=pl.Utf8).alias("sparql_url"),
                pl.lit("repository").cast(pl.Utf8).alias("access_type"),
                pl.lit(None, dtype=pl.Utf8).alias("rdf_format"),
                pl.col("total_bytes").cast(pl.Int64).alias("size_bytes"),
                (pl.col("total_bytes") / 1_048_576).round(2).cast(pl.Float64).alias("size_mb"),
                pl.lit(False).cast(pl.Boolean).alias("is_downloaded"),
                pl.lit(False).cast(pl.Boolean).alias("preselected"),
            )
            .unique(subset=["record_title"], keep="first", maintain_order=True)
        )

    def fetch_df(self, force_refresh: bool = False) -> pl.DataFrame:
        """Restituisce il DataFrame standardizzato usando la cache JSON locale se disponibile."""
        raw_catalog = self._download_catalog(force_refresh=force_refresh)
        return self._process_catalog(raw_catalog)

    def force_redownload(self) -> pl.DataFrame:
        """Forza il riscaricamento da BigQuery ignorando e sovrascrivendo la cache JSON locale."""
        return self.fetch_df(force_refresh=True)