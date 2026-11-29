import asyncio

import polars as pl
from rnet import Client, Impersonate

from harvesters.base import BaseRDFHarvester
from config import settings

class LodCloudHarvester(BaseRDFHarvester):
    RAW_SCHEMA = pl.Schema({
        "_id": pl.Utf8,
        "title": pl.Utf8,
        "domain": pl.Utf8,
        "description": pl.Struct({"en": pl.Utf8}),
        "full_download": pl.List(
            pl.Struct({
                "title": pl.Utf8,
                "description": pl.Utf8,
                "media_type": pl.Utf8,
                "download_url": pl.Utf8,
            })
        ),
        "other_download": pl.List(
            pl.Struct({
                "title": pl.Utf8,
                "description": pl.Utf8,
                "access_url": pl.Utf8,
            })
        ),
        "sparql": pl.List(
            pl.Struct({
                "description": pl.Utf8,
                "access_url": pl.Utf8,
            })
        ),
    })

    def __init__(self, source_name: str = "LOD Cloud") -> None:
        super().__init__(source_name)
        self.source_name = "LOD Cloud"
        self.catalog_url = settings.lodcloud_catalog_url

    async def _download_catalog(self) -> dict:
        """Downloads the raw LOD Cloud JSON catalog."""
        client = Client(impersonate=Impersonate.Chrome137)
        resp = await client.get(self.catalog_url.__str__())
        if resp.status >= 400:
            raise Exception("Failed to download catalog")
        return await resp.json()

    def _process_catalog(self, catalog: dict) -> pl.DataFrame:
        """Parses the JSON catalog into a Polars DataFrame capturing download URLs, SPARQL endpoints, and formats."""
        df = (
            pl.from_dicts(list(catalog.values()), schema=self.RAW_SCHEMA)
            .select(
                pl.lit("lod-cloud").alias("source"),
                pl.col("_id").alias("repo_or_id"),
                pl.col("title").alias("record_title"),
                pl.col("domain"),
                pl.col("description").struct.field("en").alias("description"),
                pl.lit(None).alias("filename"),

                # Combine full_download and other_download into your List[Struct] format
                pl.concat_list([
                    pl.col("full_download").list.eval(
                        pl.struct(
                            source_name=pl.coalesce(
                                pl.element().struct.field("title"),
                                pl.element().struct.field("description"),
                            ),
                            url=pl.element().struct.field("download_url"),
                        )
                    ),
                    pl.col("other_download").list.eval(
                        pl.struct(
                            source_name=pl.coalesce(
                                pl.element().struct.field("title"),
                                pl.element().struct.field("description"),
                            ),
                            url=pl.element().struct.field("access_url"),
                        )
                    ),
                ]).alias("downloads"),

                # Extract the first SPARQL endpoint URL if available
                pl.col("sparql").list.first().struct.field("access_url").alias("sparql_url"),

                # Infer access_type based on whether a SPARQL endpoint exists
                pl.when(pl.col("sparql").list.len() > 0)
                .then(pl.lit("sparql"))
                .otherwise(pl.lit("download"))
                .alias("access_type"),

                # Grab media_type from the first full_download item if present
                pl.col("full_download").list.first().struct.field("media_type").alias("rdf_format"),

                pl.lit(None).alias("size_bytes"),
                pl.lit(None).alias("size_mb"),
                pl.lit(False).alias("is_downloaded"),
                pl.lit(True).alias("preselected"),
            )
            .cast(BaseRDFHarvester.SCHEMA)
        )
        return df

    def fetch_df(self) -> pl.DataFrame:
        """Orchestrates downloading and processing the LOD Cloud catalog into a Polars DataFrame."""
        catalog = asyncio.run(self._download_catalog())
        return self._process_catalog(catalog)
