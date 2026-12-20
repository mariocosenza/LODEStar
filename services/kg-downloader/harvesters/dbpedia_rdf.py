from typing import Any

import polars as pl
import httpx2
from sparqlx import SPARQLWrapper
from config import settings
from harvesters.base import BaseRDFHarvester


class DBpediaHarvester(BaseRDFHarvester):
    DATABUS_ENDPOINT = "https://databus.dbpedia.org/sparql"

    RAW_SCHEMA = pl.Schema({
        "group": pl.Utf8,
        "title": pl.Utf8,
        "file": pl.Utf8,
        "artifact": pl.Utf8,
        "version": pl.Utf8,
        "license": pl.Utf8,
        "size": pl.Utf8,
        "format": pl.Utf8,
        "compression": pl.Utf8,
    })

    def __init__(self, source_name: str = "DBpedia") -> None:
        super().__init__(source_name)
        self.source_name = source_name

    def _build_query(self) -> str:
        """Builds the DBpedia Databus SPARQL query using the current graph size limit (converted from MB to bytes)."""
        max_bytes = int(settings.graph_size_limit * 1_048_576)
        return f"""
        PREFIX xsd:     <http://www.w3.org/2001/XMLSchema#>
        PREFIX dcat:    <http://www.w3.org/ns/dcat#>
        PREFIX dct:     <http://purl.org/dc/terms/>
        PREFIX databus: <https://dataid.dbpedia.org/databus#>

        SELECT ?group (SAMPLE(?t) AS ?title) (MIN(?row) AS ?pick)
        WHERE {{
          {{
            SELECT ?group ?artifact (MAX(CONCAT(STR(?v), "|", STR(?d))) AS ?best) WHERE {{
              ?d databus:account <https://databus.dbpedia.org/dbpedia> ;
                 databus:group ?group ;
                 databus:artifact ?artifact ;
                 dct:hasVersion ?v .
            }}
            GROUP BY ?group ?artifact
          }}
          BIND(STRBEFORE(?best, "|") AS ?version)
          BIND(IRI(STRAFTER(?best, "|")) AS ?dataset)

          OPTIONAL {{ ?group dct:title ?t . }}
          GRAPH ?g {{
            ?dataset dcat:distribution ?distribution ;
                     dct:license ?license .
            ?distribution databus:file ?f ;
                          databus:formatExtension ?fmt ;
                          databus:compression ?comp ;
                          dcat:byteSize ?sz .
          }}
          FILTER(xsd:decimal(?sz) > 0 && xsd:decimal(?sz) <= {max_bytes})

          BIND(CONCAT(
            STR(?f), "|",
            STR(?artifact), "|",
            STR(?version), "|",
            STR(?license), "|",
            STR(?sz), "|",
            STR(?fmt), "|",
            STR(?comp)
          ) AS ?row)
        }}
        GROUP BY ?group
        ORDER BY ?group
        """

    def _download_catalog(self) -> list[dict[str, Any]]:
        """Executes the SPARQL query against DBpedia Databus and explicitly closes the HTTP client."""
        client = httpx2.Client(timeout=60.0)
        try:
            wrapper = SPARQLWrapper(
                sparql_endpoint=self.DATABUS_ENDPOINT,
                client=client,
            )
            resp = wrapper.query(self._build_query(), response_format="json")
            resp.raise_for_status()
            payload = resp.json()
        finally:
            client.close()

        bindings: list[dict[str, dict[str, Any]]] = payload.get("results", {}).get("bindings", [])
        rows: list[dict[str, Any]] = []

        for binding in bindings:
            group = binding.get("group", {}).get("value")
            title = binding.get("title", {}).get("value")
            pick = binding.get("pick", {}).get("value") or ""

            parts = pick.split("|", 6)
            parts.extend([""] * (7 - len(parts)))
            file_url, artifact, version, license_uri, size, fmt, compression = (
                part or None for part in parts
            )

            rows.append({
                "group": group,
                "title": title,
                "file": file_url,
                "artifact": artifact,
                "version": version,
                "license": license_uri,
                "size": size,
                "format": fmt,
                "compression": compression,
            })

        return rows

    def _process_catalog(self, rows: list[dict[str, Any]]) -> pl.DataFrame:
        """Parses raw Databus query rows into a Polars DataFrame matching BaseRDFHarvester.SCHEMA."""
        if not rows:
            return pl.DataFrame(schema=BaseRDFHarvester.SCHEMA)

        downloads_dtype = pl.List(
            pl.Struct({"source_name": pl.Utf8, "url": pl.Utf8})
        )
        size_bytes_expr = (
            pl.col("size")
            .str.strip_chars()
            .cast(pl.Float64, strict=False)
            .cast(pl.Int64, strict=False)
        )
        size_mb_expr = (
            pl.when(size_bytes_expr.is_not_null() & (size_bytes_expr > 0))
            .then((size_bytes_expr / 1_048_576).round(2).clip(lower_bound=0.01))
            .otherwise(pl.lit(None, dtype=pl.Float64))
        )
        filename_expr = pl.col("file").str.split("/").list.last()
        description_expr = pl.concat_str(
            [
                pl.when(pl.col("version").is_not_null())
                .then(pl.concat_str([pl.lit("Version: "), pl.col("version")]))
                .otherwise(pl.lit(None, dtype=pl.Utf8)),
                pl.when(pl.col("license").is_not_null())
                .then(pl.concat_str([pl.lit("License: "), pl.col("license")]))
                .otherwise(pl.lit(None, dtype=pl.Utf8)),
            ],
            separator=" | ",
            ignore_nulls=True,
        )

        df = (
            pl.from_dicts(rows, schema=self.RAW_SCHEMA)
            .select(
                pl.lit(self.source_name).alias("source"),
                pl.coalesce(pl.col("artifact"), pl.col("group")).alias("repo_or_id"),
                pl.coalesce(
                    pl.col("title"),
                    pl.col("artifact").str.split("/").list.last(),
                    pl.col("group").str.split("/").list.last(),
                ).alias("record_title"),
                pl.col("group").str.split("/").list.last().alias("domain"),
                pl.when(description_expr != "")
                .then(description_expr)
                .otherwise(pl.lit(None, dtype=pl.Utf8))
                .alias("description"),
                filename_expr.alias("filename"),
                pl.when(pl.col("file").is_not_null() & (pl.col("file") != ""))
                .then(
                    pl.concat_list([
                        pl.struct(
                            source_name=filename_expr,
                            url=pl.col("file"),
                        )
                    ])
                )
                .otherwise(pl.lit([], dtype=downloads_dtype))
                .alias("downloads"),
                pl.lit(self.DATABUS_ENDPOINT).alias("sparql_url"),
                pl.lit("download").alias("access_type"),
                pl.when(
                    pl.col("format").is_not_null()
                    & pl.col("compression").is_not_null()
                    & (pl.col("compression").str.to_lowercase() != "none")
                    & (pl.col("compression") != "")
                )
                .then(
                    pl.concat_str(
                        [pl.col("format"), pl.col("compression")],
                        separator=".",
                    )
                )
                .otherwise(pl.col("format"))
                .alias("rdf_format"),
                size_bytes_expr.alias("size_bytes"),
                size_mb_expr.alias("size_mb"),
                pl.lit(False).alias("is_downloaded"),
                pl.lit(True).alias("preselected"),
            )
            .cast(BaseRDFHarvester.SCHEMA)
        )
        return df

    def fetch_df(self, force_refresh: bool = False) -> pl.DataFrame:
        """Orchestrates querying and processing DBpedia Databus datasets into a Polars DataFrame."""
        rows = self._download_catalog()
        return self._process_catalog(rows)