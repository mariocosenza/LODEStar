import polars as pl
from harvesters.base import BaseRDFHarvester


class GitHubHarvester(BaseRDFHarvester):
    def __init__(self, source_name: str, query: str = "topic:rdf", limit: int = 5, token: str = "",
                 download_dir: str = "downloads") -> None:
        super().__init__(source_name)

    def fetch_df(self) -> pl.DataFrame:
        """Queries GitHub RDF repositories and returns a standardized Polars DataFrame."""
        pass





