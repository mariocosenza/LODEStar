from abc import ABC, abstractmethod
from typing import Callable
import polars as pl


class BaseRDFHarvester(ABC):
    SCHEMA: pl.Schema = pl.Schema({
        "source": pl.Utf8,
        "repo_or_id": pl.Utf8,
        "record_title": pl.Utf8,
        "domain": pl.Utf8,
        "description": pl.Utf8,
        "filename": pl.Utf8,
        "downloads": pl.List(
            pl.Struct({
                "source_name": pl.Utf8,
                "url": pl.Utf8,
            })
        ),
        "sparql_url": pl.Utf8,
        "access_type": pl.Utf8,
        "rdf_format": pl.Utf8,
        "size_bytes": pl.Int64,
        "size_mb": pl.Float64,
        "is_downloaded": pl.Boolean,
        "preselected": pl.Boolean,
    })

    def __init__(self, source_name: str, base_download_dir: str = "downloads") -> None:
        pass

    @abstractmethod
    def fetch_df(self) -> pl.DataFrame:
        """Fetches source entries and returns a Polars DataFrame adhering to BaseRDFHarvester.SCHEMA."""
        pass

    def _finalize_df(self, raw_rows: list[dict]) -> pl.DataFrame:
        """Builds a schema-enforced Polars DataFrame and computes `access_type` and `size_mb` expressions."""
        pass

    def download_row(
        self,
        row: dict,
        overwrite: bool = False,
        progress_callback: Callable[[str, int, int], None] | None = None,
    ) -> str | None:
        """Downloads a single DataFrame row (extracted via `.iter_rows(named=True)`) and reports progress."""
        pass
