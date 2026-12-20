import math
import shutil
from collections.abc import Callable
from enum import StrEnum
from pathlib import Path
from typing import Any

import polars as pl
from InquirerPy import inquirer
from InquirerPy.base.control import Choice
from InquirerPy.separator import Separator

from cli.seletor import DatasetSelectorUI
from config import settings
from harvesters.base import BaseRDFHarvester
from storage import KGStorageRepository


class MainMenuAction(StrEnum):
    LIST = "list"
    SEARCH_LOCAL = "search_local"
    SEARCH = "search"
    SETTINGS = "settings"
    IMPORTER = "importer"
    BACK = "back"


class SourceSelectionMenuAction(StrEnum):
    ALL = "all"
    ZENODO = "zenodo"
    LOD_CLOUD = "lod_cloud"
    GITHUB = "github"
    DBPEDIA = "dbpedia"
    BACK = "back"


def show_main_menu() -> MainMenuAction:
    """Displays the top-level menu."""
    settings.ensure_env_file()
    action = inquirer.select(
        message="Select an action:",
        choices=[
            Choice(name="List downloaded KG", value=MainMenuAction.LIST),
            Choice(name="Search local KGs", value=MainMenuAction.SEARCH_LOCAL),
            Choice(name="Search KG to Download", value=MainMenuAction.SEARCH),
            Choice(name="Local Importer", value=MainMenuAction.IMPORTER),
            Choice(name="Settings", value=MainMenuAction.SETTINGS),
            Separator(),
            Choice(name="Back / Exit", value=MainMenuAction.BACK),
        ],
    ).execute()
    return MainMenuAction(action)


def show_source_selection_menu() -> SourceSelectionMenuAction:
    """Displays the source filter menu after selecting 'Search KG to Download'."""
    action = inquirer.select(
        message="Select a source:",
        choices=[
            Choice(name="All", value=SourceSelectionMenuAction.ALL),
            Choice(name="Zenodo", value=SourceSelectionMenuAction.ZENODO),
            Choice(name="LOD Cloud", value=SourceSelectionMenuAction.LOD_CLOUD),
            Choice(name="GitHub", value=SourceSelectionMenuAction.GITHUB),
            Choice(name="DBpedia", value=SourceSelectionMenuAction.DBPEDIA),
            Separator(),
            Choice(name="Back", value=SourceSelectionMenuAction.BACK),
        ],
    ).execute()
    return SourceSelectionMenuAction(action)


def update_github_token() -> None:
    current = settings.github_token
    masked = f"{current[:4]}***" if len(current) > 4 else ("***" if current else "<empty>")
    print(f"Current GitHub Token: {masked}")
    value = inquirer.secret(message="Enter GitHub Token (leave empty to go back):").execute()
    if value.strip():
        settings.update_env_variable("github_token", value)


def update_zenodo_token() -> None:
    current = settings.zenodo_token
    masked = f"{current[:4]}***" if len(current) > 4 else ("***" if current else "<empty>")
    print(f"Current Zenodo Token: {masked}")
    value = inquirer.secret(message="Enter Zenodo Token (leave empty to go back):").execute()
    if value.strip():
        settings.update_env_variable("zenodo_token", value)


def update_github_limit() -> None:
    current = settings.github_limit
    print(f"Current GitHub Limit: {current}")
    raw = inquirer.text(message="Enter GitHub Limit (leave empty to go back):").execute()
    if raw.strip():
        settings.update_env_variable("github_limit", int(raw))


def update_zenodo_limit() -> None:
    current = settings.zenodo_limit
    print(f"Current Zenodo Limit: {current}")
    raw = inquirer.text(message="Enter Zenodo Limit (leave empty to go back):").execute()
    if raw.strip():
        settings.update_env_variable("zenodo_limit", int(raw))


def update_lodcloud_limit() -> None:
    current = settings.lodcloud_limit
    print(f"Current LOD Cloud Limit: {current}")
    raw = inquirer.text(message="Enter LOD Cloud Limit (leave empty to go back):").execute()
    if raw.strip():
        settings.update_env_variable("lodcloud_limit", int(raw))


def update_lodcloud_catalog_url() -> None:
    current = settings.lodcloud_catalog_url
    print(f"Current LOD Cloud Catalog URL: {current}")
    value = inquirer.text(message="Enter LOD Cloud Catalog URL (leave empty to go back):").execute()
    if value.strip():
        settings.update_env_variable("lodcloud_catalog_url", value)


def update_graph_size_limit() -> None:
    current = settings.graph_size_limit
    print(f"Current Graph Size Limit: {current}")
    raw = inquirer.text(message="Enter Graph Size Limit (leave empty to go back):").execute()
    if raw.strip():
        settings.update_env_variable("graph_size_limit", int(raw))


def update_page_size() -> None:
    current = settings.page_size
    print(f"Current Page Size: {current}")
    raw = inquirer.text(message="Enter Page Size (leave empty to go back):").execute()
    if raw.strip():
        settings.update_env_variable("page_size", int(raw))


def update_download_dir() -> None:
    current = settings.download_dir
    print(f"Current Download Directory: {current}")
    value = inquirer.text(message="Enter Download Directory (leave empty to go back):").execute()
    if value.strip():
        settings.update_env_variable("download_dir", value)


def update_database_url() -> None:
    current = settings.database_url
    print(f"Current Database URL: {current}")
    value = inquirer.text(message="Enter Database URL (leave empty to go back):").execute()
    if value.strip():
        settings.update_env_variable("database_url", value)


def update_file_types() -> None:
    current = settings.file_types
    print(f"Current File Types: {', '.join(current)}")
    raw = inquirer.text(message="Enter File Types (comma-separated, leave empty to go back):").execute()
    if raw.strip():
        value = [item.strip() for item in raw.split(",") if item.strip()]
        settings.update_env_variable("file_types", value)


def show_settings_menu() -> None:
    while True:
        action: Callable[[], None] | None = inquirer.select(
            message="Select a setting to update:",
            choices=[
                Choice(name="GitHub Token", value=update_github_token),
                Choice(name="Zenodo Token", value=update_zenodo_token),
                Choice(name="GitHub Limit", value=update_github_limit),
                Choice(name="Zenodo Limit", value=update_zenodo_limit),
                Choice(name="LOD Cloud Limit", value=update_lodcloud_limit),
                Choice(name="LOD Cloud Catalog URL", value=update_lodcloud_catalog_url),
                Choice(name="Graph Size Limit", value=update_graph_size_limit),
                Choice(name="Page Size", value=update_page_size),
                Choice(name="Download Directory", value=update_download_dir),
                Choice(name="Database URL", value=update_database_url),
                Choice(name="File Types", value=update_file_types),
                Separator(),
                Choice(name="Back", value=None),
            ],
        ).execute()

        if action is None:
            return

        action()


def display_downloaded_kgs(downloaded_items: pl.DataFrame) -> pl.DataFrame:
    """Renders a formatted list/table of KGs for selection."""
    return DatasetSelectorUI(
        page_size=settings.page_size,
        max_lod_size_mb=settings.graph_size_limit,
    ).select(downloaded_items)


def search_local_kgs(downloaded_only: bool = True) -> None:
    """Interactive fuzzy search over locally stored KGs using KGStorageRepository.search_by_name."""
    repo = KGStorageRepository()

    while True:
        query: str = inquirer.text(
            message="Enter KG name to search (leave empty to go back):",
        ).execute().strip()

        if not query:
            return

        results = repo.search_by_name(query, downloaded_only=downloaded_only)
        if not results:
            print(f"No KGs matching '{query}'.")
        else:
            print(f"\nFound {len(results)} match(es):")
            print("ID | Source | Title | Filename | Local Path")
            for record in results:
                print(
                    f"{record['id']} | {record['source']} | "
                    f"{record['record_title']} | {record['filename']} | {record['local_path']}"
                )

        next_action: str = inquirer.select(
            message="What would you like to do next?",
            choices=[
                Choice(name="Search again", value="again"),
                Choice(name="Back", value="back"),
            ],
        ).execute()

        if next_action == "back":
            return


def display_local_kg_list() -> None:
    repo = KGStorageRepository()
    while True:
        items = repo.list_downloaded_kgs()
        if not items:
            print("No KGs downloaded yet")
        else:
            print("Title | Filename | SPARQL Endpoint | Local Path | Downloaded")
            for item in items:
                print(item)

        action: str = inquirer.select(
            message="Select an action:",
            choices=[
                Choice(name="Search KGs by name", value="search"),
                Choice(name="Back", value="back"),
            ],
        ).execute()

        if action == "search":
            search_local_kgs(downloaded_only=True)
        else:
            return


def paginated_dataset_selector(
    datasets: list[dict[str, Any]],
    page_size: int | None = None,
) -> list[dict[str, Any]] | None:
    """
    Paginated interactive multi-select UI supporting:
    - Next / Previous page navigation
    - Pre-selected default items (all non-downloaded items)
    - Visual indicator for already-downloaded items (manual selection triggers overwrite warning)
    - Back option (returns None)
    """
    if not datasets:
        print("No datasets available.")
        return None

    effective_page_size = page_size or settings.page_size
    total_pages = max(1, math.ceil(len(datasets) / effective_page_size))
    current_page = 0
    selected_indices: set[int] = {
        idx for idx, item in enumerate(datasets) if not bool(item.get("is_downloaded", False))
    }

    while True:
        start = current_page * effective_page_size
        end = min(start + effective_page_size, len(datasets))
        page_indices = list(range(start, end))

        choices: list[Choice | Separator] = []
        for idx in page_indices:
            item = datasets[idx]
            title = str(item.get("record_title") or item.get("repo_or_id") or f"Dataset #{idx}")
            source = str(item.get("source") or "Unknown")
            size_mb = item.get("size_mb")
            size_label = f"{size_mb:.2f} MB" if isinstance(size_mb, (int, float)) else "unknown size"
            downloaded_tag = (
                " [ALREADY DOWNLOADED - selecting will warn to overwrite]"
                if item.get("is_downloaded")
                else ""
            )
            label = f"[{source}] {title} ({size_label}){downloaded_tag}"
            choices.append(Choice(name=label, value=idx, enabled=idx in selected_indices))

        choices.append(Separator())
        if current_page > 0:
            choices.append(Choice(name="<- Previous page", value="__prev__", enabled=False))
        if current_page < total_pages - 1:
            choices.append(Choice(name="-> Next page", value="__next__", enabled=False))
        choices.append(Choice(name="Confirm selection", value="__done__", enabled=False))
        choices.append(Choice(name="Back", value="__back__", enabled=False))

        picked: list[int | str] = inquirer.checkbox(
            message=f"Select datasets (Page {current_page + 1}/{total_pages} | {len(selected_indices)} selected):",
            choices=choices,
            instruction="(Space to toggle, Enter to confirm/navigate)",
        ).execute()

        if "__back__" in picked:
            return None

        picked_page_indices = {val for val in picked if isinstance(val, int)}
        selected_indices = (selected_indices - set(page_indices)) | picked_page_indices

        if "__prev__" in picked and current_page > 0:
            current_page -= 1
            continue
        if "__next__" in picked and current_page < total_pages - 1:
            current_page += 1
            continue

        return [datasets[idx] for idx in sorted(selected_indices)]


def confirm_overwrite_existing(
    existing_items: list[dict[str, Any]],
) -> list[dict[str, Any]] | None:
    """Warns when selected items are already downloaded and asks which to overwrite. Returns None on Back."""
    if not existing_items:
        return []

    print(f"\nWARNING: {len(existing_items)} selected dataset(s) are already downloaded locally.")
    choices: list[Choice | Separator] = []
    for idx, item in enumerate(existing_items):
        title = str(item.get("record_title") or item.get("repo_or_id") or f"Item #{idx}")
        source = str(item.get("source") or "Unknown")
        existing_file = item.get("filename") or ""
        file_note = f" -> {existing_file}" if existing_file else ""
        choices.append(Choice(name=f"[{source}] {title}{file_note}", value=idx, enabled=False))

    choices.append(Separator())
    choices.append(Choice(name="Back", value="__back__", enabled=False))

    confirmed: list[int | str] = inquirer.checkbox(
        message="WARNING: Overwrite existing files? Select items to overwrite (leave unchecked to skip):",
        choices=choices,
    ).execute()

    if "__back__" in confirmed:
        return None

    confirmed_indices = sorted(val for val in confirmed if isinstance(val, int))
    return [existing_items[idx] for idx in confirmed_indices]


def confirm_multi_file_bundle(
    multi_file_items: list[dict[str, Any]],
) -> list[dict[str, Any]] | None:
    """Prompts the user to choose ONE file for multi-file datasets. Returns None on Back."""
    if not multi_file_items:
        return []

    filtered_items: list[dict[str, Any]] = []
    for item in multi_file_items:
        raw_downloads = item.get("downloads")
        downloads: list[dict[str, Any]] = raw_downloads if isinstance(raw_downloads, list) else []
        if len(downloads) <= 1:
            filtered_items.append(item)
            continue

        title = str(item.get("record_title") or item.get("repo_or_id") or "Multi-file dataset")
        source = str(item.get("source") or "Dataset")
        file_choices: list[Choice | Separator] = []
        for file_idx, file_entry in enumerate(downloads):
            fname = str(
                file_entry.get("source_name")
                or file_entry.get("filename")
                or file_entry.get("url")
                or f"File #{file_idx + 1}"
            )
            file_choices.append(Choice(name=fname, value=file_idx))

        file_choices.append(Separator())
        file_choices.append(Choice(name="Skip this dataset", value="__skip__"))
        file_choices.append(Choice(name="Back", value="__back__"))

        chosen: int | str = inquirer.select(
            message=f"[{source}] '{title}' has {len(downloads)} files. Choose ONE file to download:",
            choices=file_choices,
        ).execute()

        if chosen == "__back__":
            return None
        if chosen == "__skip__":
            continue

        chosen_entry = downloads[int(chosen)]
        updated_item = dict(item)
        updated_item["downloads"] = [chosen_entry]
        updated_item["filename"] = str(
            chosen_entry.get("source_name")
            or chosen_entry.get("filename")
            or updated_item.get("filename")
            or ""
        )
        filtered_items.append(updated_item)

    return filtered_items


def confirm_final_download(items: list[dict[str, Any]]) -> bool:
    """Displays total file count and aggregate size in MB before starting downloads. Returns False on Back."""
    if not items:
        print("No datasets selected for download.")
        return False

    total_files = len(items)
    total_size_mb = sum(
        float(size) for item in items if isinstance((size := item.get("size_mb")), (int, float))
    )

    print(
        f"\nReady to download {len(items)} dataset(s) "
        f"({total_files} file(s), ~{total_size_mb:.2f} MB total)."
    )
    action: bool = inquirer.select(
        message="Proceed with download?",
        choices=[
            Choice(name="Proceed with download", value=True),
            Choice(name="Back", value=False),
        ],
    ).execute()
    return action


def report_download_progress(
    filename: str,
    current_file_idx: int,
    total_files: int,
    bytes_done: int,
    total_bytes: int | None,
) -> None:
    """Provides real-time terminal feedback during single and multi-file downloads."""
    done_mb = bytes_done / 1_048_576
    if total_bytes is not None and total_bytes > 0:
        total_mb = total_bytes / 1_048_576
        pct = min(100.0, (bytes_done / total_bytes) * 100.0)
        status = f"[{current_file_idx}/{total_files}] {filename}: {done_mb:.2f}/{total_mb:.2f} MB ({pct:5.1f}%)"
    else:
        status = f"[{current_file_idx}/{total_files}] {filename}: {done_mb:.2f} MB downloaded"

    end_char = "\n" if (total_bytes is not None and bytes_done >= total_bytes) else ""
    print(f"\r{status:<80}", end=end_char, flush=True)


def _is_valid_local_kg_path(raw_path: str) -> bool:
    path = Path(raw_path.strip()).expanduser()
    if not path.is_file():
        return False
    configured_exts = {f".{ext.lower().lstrip('.')}" for ext in settings.file_types if ext.strip()}
    allowed_exts = configured_exts | BaseRDFHarvester.ARCHIVE_EXTENSIONS
    return any(ext in allowed_exts for ext in path.suffixes)


def local_importer() -> None:
    """Imports local RDF files into the KG."""
    selected_path_str: str = inquirer.filepath(
        message="Select a local RDF file to import (leave empty to go back):",
        only_files=True,
        validate=lambda raw: not raw.strip() or Path(raw.strip()).expanduser().is_file(),
        invalid_message="Please select an existing file or leave empty to go back.",
    ).execute().strip()

    if not selected_path_str:
        return

    source_path = Path(selected_path_str).expanduser().resolve()
    if not source_path.is_file():
        print(f"File not found: {source_path}")
        return

    if not _is_valid_local_kg_path(str(source_path)):
        print(f"Unsupported file type: {source_path.name}")
        return

    default_title = source_path.stem
    record_title: str = inquirer.text(
        message="Enter dataset title:",
        default=default_title,
    ).execute().strip() or default_title

    domain_raw: str = inquirer.text(
        message="Enter domain/keywords (optional):",
        default="",
    ).execute().strip()

    description_raw: str = inquirer.text(
        message="Enter description (optional):",
        default="",
    ).execute().strip()

    copy_choice: str = inquirer.select(
        message=f"Copy file into '{settings.download_dir}'?",
        choices=[
            Choice(name="Yes, copy file", value="copy"),
            Choice(name="No, keep current path", value="keep"),
            Separator(),
            Choice(name="Back (cancel import)", value="back"),
        ],
    ).execute()

    if copy_choice == "back":
        return

    copy_to_downloads = copy_choice == "copy"

    safe_filename = BaseRDFHarvester.sanitize_windows_filename(
        source_path.name,
        fallback="local_dataset.rdf",
    )
    repo_slug = BaseRDFHarvester.sanitize_windows_filename(
        record_title,
        fallback=source_path.stem,
    )

    if copy_to_downloads:
        target_dir = Path(settings.download_dir) / "Local" / repo_slug
        target_dir.mkdir(parents=True, exist_ok=True)
        dest_path = target_dir / safe_filename
        if dest_path.exists():
            overwrite_choice: str = inquirer.select(
                message=f"'{dest_path}' already exists. What would you like to do?",
                choices=[
                    Choice(name="Overwrite existing file", value="overwrite"),
                    Choice(name="Back (cancel import)", value="back"),
                ],
            ).execute()
            if overwrite_choice == "back":
                print("Import cancelled.")
                return
        if source_path != dest_path.resolve():
            shutil.copy2(source_path, dest_path)
        stored_path = str(dest_path)
    else:
        stored_path = str(source_path)

    size_bytes = source_path.stat().st_size
    rdf_format = source_path.suffix.lstrip(".").lower() or None

    item: dict[str, Any] = {
        "source": "Local",
        "repo_or_id": repo_slug,
        "record_title": record_title,
        "domain": domain_raw or None,
        "description": description_raw or None,
        "filename": safe_filename,
        "downloads": [{"source_name": safe_filename, "url": source_path.as_uri()}],
        "sparql_url": None,
        "access_type": "local",
        "rdf_format": rdf_format,
        "size_bytes": size_bytes,
        "size_mb": round(size_bytes / 1_048_576, 2),
        "is_downloaded": True,
        "preselected": False,
    }

    KGStorageRepository().save_record(item, stored_path)
    print(f"Imported '{record_title}' ({safe_filename}) -> {stored_path}")