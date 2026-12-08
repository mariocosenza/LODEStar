from abc import ABC, abstractmethod
import asyncio
from collections.abc import Callable
from pathlib import Path
import re
from typing import Any
from urllib.parse import unquote, urlparse

import polars as pl
from rnet import Client, HeaderMap

from config import settings
from storage import KGStorageRepository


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

    ARCHIVE_EXTENSIONS: frozenset[str] = frozenset({
        ".zip",".tar",".gz",".tgz",".bz2",".xz",".7z",".hdt",
    })

    BLOCKED_EXTENSIONS: frozenset[str] = frozenset({
        ".html",".htm",".xhtml",".php",".asp",".aspx",".jsp",".css",".js",".png",".jpg",".jpeg",".gif",".svg",".pdf",
    })

    BLOCKED_MIME_PREFIXES: tuple[str, ...] = (
        "text/html","application/xhtml+xml","text/css","application/javascript","text/javascript","image/",
    )

    WINDOWS_RESERVED_NAMES: frozenset[str] = frozenset({
        "CON", "PRN", "AUX", "NUL",
        "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
        "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
    })

    HTML_SNIFF_PATTERN = re.compile(
        rb"^\s*(?:<!doctype\s+html|<html\b|<head\b|<body\b)",
        re.IGNORECASE,
    )

    def __init__(self, source_name: str, base_download_dir: str | None = None) -> None:
        self.source_name = source_name
        self.base_download_dir = Path(base_download_dir or settings.download_dir)

    @abstractmethod
    def fetch_df(self, force_refresh: bool = False) -> pl.DataFrame:
        """Fetches source entries and returns a Polars DataFrame adhering to BaseRDFHarvester.SCHEMA."""
        pass

    def download_selected_rows(
        self,
        row_indices: list[int],
        overwrite: bool = False,
        progress_callback: Callable[[str, int, int], None] | None = None,
    ) -> dict[str, list[str | None]]:
        """Downloads the selected rows from the standardized DataFrame via `download_row`."""
        df = self.fetch_df()
        if not row_indices:
            return {}

        all_rows: list[dict[str, Any]] = df.to_dicts()
        results: dict[str, list[str | None]] = {}

        for idx in row_indices:
            row = all_rows[idx]
            source_key = str(row["source"])
            path = self.download_row(
                row,
                overwrite=overwrite,
                progress_callback=progress_callback,
            )
            results.setdefault(source_key, []).append(path)

        return results

    def download_row(
        self,
        row: dict[str, Any],
        overwrite: bool = False,
        progress_callback: Callable[[str, int, int], None] | None = None,
    ) -> str | None:
        """Downloads a single DataFrame row if it is a valid KG file (skipping HTML/non-KG files)."""
        return asyncio.run(
            self._download_row_async(
                row=row,
                overwrite=overwrite,
                progress_callback=progress_callback,
            )
        )

    async def _download_row_async(
        self,
        row: dict[str, Any],
        overwrite: bool = False,
        progress_callback: Callable[[str, int, int], None] | None = None,
    ) -> str | None:
        raw_downloads = row.get("downloads")
        downloads: list[dict[str, Any]] = raw_downloads if isinstance(raw_downloads, list) else []
        if not downloads:
            return None

        target_dir = self._resolve_target_dir(row)
        client = Client()
        saved_paths: list[Path] = []

        for entry in downloads[:1]:
            saved_path = await self._download_single_entry(
                client=client,
                entry=entry,
                row=row,
                target_dir=target_dir,
                overwrite=overwrite,
                progress_callback=progress_callback,
            )
            if saved_path is not None:
                saved_paths.append(saved_path)

        if not saved_paths:
            return None

        saved_file = saved_paths[0]
        updated_row = dict(row)
        updated_row["filename"] = saved_file.name
        KGStorageRepository().save_record(updated_row, str(saved_file))
        return str(saved_file)

    def _resolve_target_dir(self, row: dict[str, Any]) -> Path:
        source_slug = self.sanitize_windows_filename(str(row.get("source") or self.source_name), fallback="source")
        record_slug = self.sanitize_windows_filename(
            str(row.get("repo_or_id") or row.get("record_title") or "dataset"),
            fallback="dataset",
        )
        target_dir = self.base_download_dir / source_slug / record_slug
        target_dir.mkdir(parents=True, exist_ok=True)
        return target_dir

    async def _download_single_entry(
        self,
        client: Client,
        entry: dict[str, Any],
        row: dict[str, Any],
        target_dir: Path,
        overwrite: bool,
        progress_callback: Callable[[str, int, int], None] | None,
    ) -> Path | None:
        raw_url = str(entry.get("url") or "").strip()
        if not raw_url:
            return None

        url, candidate_name, headers = self._prepare_download_target(
            raw_url,
            entry.get("source_name"),
            row,
        )
        if not self._is_allowed_kg_filename(candidate_name, url):
            print(f"Skipping non-KG or HTML target: {candidate_name} ({url})")
            return None

        safe_filename = self.sanitize_windows_filename(candidate_name, fallback="dataset.rdf")
        dest_path = target_dir / safe_filename
        if dest_path.exists() and not overwrite:
            return dest_path

        response = await client.get(url, headers=headers)
        if response.status >= 400:
            error_body = await response.text()
            raise RuntimeError(
                f"Download error for {url} (HTTP {response.status}): {error_body[:300]}"
            )

        total_bytes = self._validate_response_headers(response, safe_filename, url)
        if total_bytes is None:
            return None

        success = await self._stream_to_disk(response, dest_path, url, total_bytes, progress_callback)
        return dest_path if success else None

    def _validate_response_headers(
        self,
        response: Any,
        candidate_name: str,
        url: str,
    ) -> int | None:
        """Returns expected byte size if valid, or None if blocked by MIME type or size limit."""
        content_type = (
            self._decode_header(response.headers.get("content-type"))
            .split(";")[0]
            .strip()
            .lower()
        )
        if any(content_type.startswith(prefix) for prefix in self.BLOCKED_MIME_PREFIXES):
            print(f"Skipping HTML/non-KG response ({content_type}) for {url}")
            return None

        length_str = self._decode_header(response.headers.get("content-length"))
        total_bytes = int(length_str) if length_str.isdigit() else 0
        max_bytes = settings.graph_size_limit * 1_048_576

        if 0 < max_bytes < total_bytes:
            print(
                f"Skipping {candidate_name}: size ({total_bytes / 1_048_576:.1f} MB) "
                f"exceeds graph_size_limit ({settings.graph_size_limit} MB)"
            )
            return None

        return total_bytes

    async def _stream_to_disk(
        self,
        response: Any,
        dest_path: Path,
        url: str,
        total_bytes: int,
        progress_callback: Callable[[str, int, int], None] | None,
    ) -> bool:
        """Streams response chunks to disk while sniffing for HTML and enforcing size limits."""
        max_bytes = settings.graph_size_limit * 1_048_576
        bytes_downloaded = 0
        first_chunk_checked = False

        with dest_path.open("wb") as file_handle:
            async for chunk in response.stream():
                chunk_bytes = bytes(chunk)
                if not chunk_bytes:
                    continue

                if not first_chunk_checked:
                    first_chunk_checked = True
                    if self.HTML_SNIFF_PATTERN.match(chunk_bytes):
                        print(f"Skipping HTML payload in content body for {url}")
                        file_handle.close()
                        dest_path.unlink(missing_ok=True)
                        return False

                bytes_downloaded += len(chunk_bytes)
                if 0 < max_bytes < bytes_downloaded:
                    print(
                        f"Aborting {dest_path.name}: exceeded graph_size_limit "
                        f"({settings.graph_size_limit} MB)"
                    )
                    file_handle.close()
                    dest_path.unlink(missing_ok=True)
                    return False

                file_handle.write(chunk_bytes)
                if progress_callback is not None:
                    progress_callback(dest_path.name, bytes_downloaded, total_bytes)

        return True

    @staticmethod
    def _decode_header(raw_value: Any) -> str:
        if isinstance(raw_value, bytes):
            return raw_value.decode("utf-8", errors="ignore")
        return str(raw_value or "")

    @classmethod
    def _prepare_download_target(
        cls,
        url: str,
        source_name: Any,
        row: dict[str, Any],
    ) -> tuple[str, str, HeaderMap]:
        """Normalizes URLs, attaches auth headers, and builds a clean, descriptive Windows-safe filename."""
        headers = HeaderMap()
        headers.insert("User-Agent", "LODEStar-Harvester/1.0")
        parsed = urlparse(url)
        netloc = parsed.netloc.lower()
        access_type = str(row.get("access_type") or "")

        if "github.com" in netloc or "githubusercontent.com" in netloc:
            if settings.github_token:
                headers.insert("Authorization", f"Bearer {settings.github_token}")

            if netloc == "github.com" and access_type == "repository":
                repo_slug = parsed.path.strip("/").removesuffix(".git")
                tarball_url = f"https://api.github.com/repos/{repo_slug}/tarball"
                filename = f"{repo_slug.replace('/', '__')}.tar.gz"
                return tarball_url, cls.sanitize_windows_filename(filename), headers

        if "zenodo.org" in netloc and settings.zenodo_token:
            headers.insert("Authorization", f"Bearer {settings.zenodo_token}")

        url_name = Path(unquote(parsed.path)).name
        raw_candidate = str(source_name or "").strip()
        if not raw_candidate or raw_candidate.lower() in {"github", "zenodo", "lod cloud"}:
            title_prefix = str(row.get("record_title") or row.get("repo_or_id") or "dataset").strip()
            raw_candidate = f"{title_prefix}_{url_name}" if url_name else f"{title_prefix}.rdf"

        return url, cls.sanitize_windows_filename(raw_candidate), headers

    @classmethod
    def _is_allowed_kg_filename(cls, filename: str, url: str) -> bool:
        """Checks filename and URL path suffixes against settings.file_types and archive extensions."""
        configured_exts = {
            f".{ext.lower().lstrip('.')}" for ext in settings.file_types if ext.strip()
        }
        allowed_exts = configured_exts | cls.ARCHIVE_EXTENSIONS

        names_to_check = [filename.lower(), Path(unquote(urlparse(url).path)).name.lower()]
        for name in names_to_check:
            suffixes = Path(name).suffixes
            if any(ext in cls.BLOCKED_EXTENSIONS for ext in suffixes):
                return False
            if any(ext in allowed_exts for ext in suffixes):
                return True
        return False

    @classmethod
    def sanitize_windows_filename(cls, value: str, fallback: str = "dataset.rdf", max_len: int = 180) -> str:
        """Produces a valid Windows filename by stripping illegal characters, trailing dots/spaces, and reserved names."""
        sanitized = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", value.strip())
        sanitized = re.sub(r"[\s_]+", "_", sanitized).strip(" ._")

        if not sanitized:
            sanitized = fallback

        stem = Path(sanitized).stem.upper()
        if stem in cls.WINDOWS_RESERVED_NAMES:
            sanitized = f"_{sanitized}"

        if len(sanitized) > max_len:
            suffix = "".join(Path(sanitized).suffixes)
            base = sanitized[: len(sanitized) - len(suffix)] if suffix else sanitized
            allowed_base_len = max(16, max_len - len(suffix))
            sanitized = f"{base[:allowed_base_len].rstrip(' ._')}{suffix}"

        return sanitized or fallback