import asyncio
import math
import re

import polars as pl
from typing import Any
from rnet import Client, HeaderMap
from config import settings
from harvesters.base import BaseRDFHarvester


class ZenodoHarvester(BaseRDFHarvester):
    BASE_URL = "https://zenodo.org/api/records"
    AUTH_MAX_PAGE_SIZE = 100
    ANON_MAX_PAGE_SIZE = 25
    MAX_INDEX_RESULTS = 10_000
    REQUEST_DELAY_SECONDS = 0.5
    BYTES_PER_MB = 1_048_576
    HTML_TAG_PATTERN = re.compile(r"<[^>]+>")

    def __init__(self, source_name: str = "zenodo") -> None:
        super().__init__(source_name)

    def fetch_df(self, force_refresh: bool = False) -> pl.DataFrame:
        """Orchestrates downloading and processing the Zenodo catalog."""
        catalog = asyncio.run(self._download_catalog())
        return self._process_catalog(catalog)

    async def _download_catalog(self) -> list[tuple[str, list[dict[str, Any]]]]:
        """Downloads raw Zenodo records for all configured file types."""
        headers, max_page_size = self._build_auth_config()
        target_limit = min(settings.zenodo_limit, self.MAX_INDEX_RESULTS)

        if target_limit <= 0:
            return []

        client = Client()
        catalog_batches: list[tuple[str, list[dict[str, Any]]]] = []

        for file_type in settings.file_types:
            hits = await self._fetch_file_type_hits(
                client=client,
                headers=headers,
                file_type=file_type,
                target_limit=target_limit,
                max_page_size=max_page_size,
            )
            catalog_batches.append((file_type, hits))

        return catalog_batches

    def _build_auth_config(self) -> tuple[HeaderMap, int]:
        """Builds rnet HeaderMap and determines the allowed page size."""
        headers = HeaderMap()
        headers.insert("Accept", "application/json")
        headers.insert("User-Agent", "LODEStar-Harvester/1.0")

        token = getattr(settings, "zenodo_token", None)
        if token:
            headers.insert("Authorization", f"Bearer {token}")
            return headers, self.AUTH_MAX_PAGE_SIZE

        return headers, self.ANON_MAX_PAGE_SIZE

    async def _fetch_file_type_hits(
        self,
        client: Client,
        headers: HeaderMap,
        file_type: str,
        target_limit: int,
        max_page_size: int,
    ) -> list[dict[str, Any]]:
        """Fetches paginated hits for a single file type up to target_limit."""
        page_size = min(target_limit, max_page_size)
        total_pages = math.ceil(target_limit / page_size)
        collected_hits: list[dict[str, Any]] = []

        for page in range(1, total_pages + 1):
            data = await self._fetch_page(client, headers, file_type, page, page_size)
            hits = data.get("hits", {}).get("hits", [])

            if not hits:
                break

            collected_hits.extend(hits)
            has_next_page = bool(data.get("links", {}).get("next"))

            if len(collected_hits) >= target_limit or not has_next_page:
                break

            await asyncio.sleep(self.REQUEST_DELAY_SECONDS)

        return collected_hits[:target_limit]

    async def _fetch_page(
        self,
        client: Client,
        headers: HeaderMap,
        file_type: str,
        page: int,
        page_size: int,
    ) -> dict[str, Any]:
        """Executes a single paginated GET request using rnet."""
        url = (
            f"{self.BASE_URL}"
            f"?q=&sort=newest&page={page}&size={page_size}&file_type={file_type}"
        )
        resp = await client.get(url, headers=headers)

        if resp.status >= 400:
            error_body = await resp.text()
            raise RuntimeError(
                f"Zenodo API error for file_type='{file_type}' on page {page} "
                f"(HTTP {resp.status}): {error_body[:300]}"
            )

        return await resp.json()

    def _process_catalog(
        self, catalog: list[tuple[str, list[dict[str, Any]]]]
    ) -> pl.DataFrame:
        """Transforms raw hits into a deduplicated Polars DataFrame matching SCHEMA."""
        rows = [
            self._parse_record(hit, file_type)
            for file_type, hits in catalog
            for hit in hits
        ]

        if not rows:
            return pl.DataFrame(schema=self.SCHEMA)

        return self._merge_duplicate_records(pl.DataFrame(rows, schema=self.SCHEMA))

    def _parse_record(self, hit: dict[str, Any], file_type: str) -> dict[str, Any]:
        """Maps a single Zenodo JSON hit into a dictionary conforming to SCHEMA."""
        metadata = hit.get("metadata", {})
        target_files = self._filter_target_files(hit.get("files", []), file_type)

        downloads = [
            {"source_name": f["key"], "url": f["links"]["self"]}
            for f in target_files
            if f.get("key") and f.get("links", {}).get("self")
        ]
        filenames = [f["key"] for f in target_files if f.get("key")]
        size_bytes = sum(f.get("size", 0) for f in target_files) if target_files else None

        return {
            "source": "Zenodo",
            "repo_or_id": str(hit.get("id", "")),
            "record_title": hit.get("title") or metadata.get("title"),
            "domain": self._extract_domain(metadata),
            "description": self._clean_description(metadata.get("description")),
            "filename": ", ".join(filenames) or None,
            "downloads": downloads,
            "sparql_url": None,
            "access_type": metadata.get("access_right"),
            "rdf_format": file_type,
            "size_bytes": size_bytes,
            "size_mb": self._bytes_to_mb(size_bytes),
            "is_downloaded": False,
            "preselected": False,
        }

    def _merge_duplicate_records(self, df: pl.DataFrame) -> pl.DataFrame:
        """Merges duplicate repo_or_id rows while combining formats, filenames, and downloads."""
        return (
            df.group_by("repo_or_id", maintain_order=True)
            .agg([
                pl.col("rdf_format").drop_nulls().unique().str.join(", "),
                pl.col("filename").drop_nulls().unique().str.join(", "),
                pl.col("downloads").explode().drop_nulls().unique(),
                pl.exclude("repo_or_id", "rdf_format", "filename", "downloads").first(),
            ])
            .select(list(self.SCHEMA.keys()))
        )

    @staticmethod
    def _filter_target_files(
        files: list[dict[str, Any]], file_type: str
    ) -> list[dict[str, Any]]:
        """Selects files matching the target extension, falling back to all files."""
        suffix = f".{file_type.lower()}"
        matching = [f for f in files if f.get("key", "").lower().endswith(suffix)]
        return matching or files

    @classmethod
    def _clean_description(cls, raw_description: str | None) -> str | None:
        """Strips HTML tags and excess whitespace from descriptions."""
        if not raw_description:
            return None
        cleaned = cls.HTML_TAG_PATTERN.sub(" ", raw_description).strip()
        return cleaned or None

    @staticmethod
    def _extract_domain(metadata: dict[str, Any]) -> str | None:
        """Joins record keywords into a comma-separated domain string."""
        keywords = metadata.get("keywords") or []
        return ", ".join(keywords) if keywords else None

    @classmethod
    def _bytes_to_mb(cls, size_bytes: int | None) -> float | None:
        """Converts bytes to megabytes rounded to two decimal places."""
        if size_bytes is None:
            return None
        return round(size_bytes / cls.BYTES_PER_MB, 2)