import polars as pl
from typing import Any
from config import settings
from harvesters.base import BaseRDFHarvester
from harvesters.github_rdf import GitHubHarvester
from harvesters.lodcloud_rdf import LodCloudHarvester
from harvesters.zenodo_rdf import ZenodoHarvester
from storage import KGStorageRepository


from cli.ui import (
    MainMenuAction,
    SourceSelectionMenuAction,
    confirm_final_download,
    confirm_multi_file_bundle,
    confirm_overwrite_existing,
    display_downloaded_kgs,
    display_local_kg_list,
    report_download_progress,
    show_main_menu,
    show_settings_menu,
    show_source_selection_menu,
    local_importer
)


def _build_harvesters() -> dict[str, BaseRDFHarvester]:
    """Instantiates all available harvesters keyed by their standardized `source` label."""
    return {
        "LOD Cloud": LodCloudHarvester(),
        "Zenodo": ZenodoHarvester(),
        "GitHub": GitHubHarvester(),
    }


def _enrich_with_storage_status(df: pl.DataFrame) -> pl.DataFrame:
    """Marks already-downloaded items (`is_downloaded=True`) and pre-selects new items (`preselected=True`)."""
    if df.is_empty():
        return df
    enriched_rows = KGStorageRepository().mark_downloaded_status(df.to_dicts())
    return pl.DataFrame(enriched_rows, schema=BaseRDFHarvester.SCHEMA)


def handle_list_downloaded() -> None:
    """Fetches locally stored KGs and displays them in the terminal."""
    display_local_kg_list()


def fetch_all_kgs(harvesters: dict[str, BaseRDFHarvester]) -> pl.DataFrame:
    """Fetches and merges Knowledge Graphs from all harvesters, deduplicating by title."""
    dfs = [h.fetch_df() for h in harvesters.values()]
    non_empty = [df for df in dfs if not df.is_empty()]
    if not non_empty:
        return pl.DataFrame(schema=BaseRDFHarvester.SCHEMA)

    return (
        pl.concat(non_empty, how="vertical")
        .with_columns(
            pl.col("record_title")
            .str.strip_chars()
            .str.to_lowercase()
            .alias("_title_key")
        )
        .unique(subset=["_title_key"], keep="first", maintain_order=True)
        .drop("_title_key")
    )


def _fetch_catalog_for_action(
    action: SourceSelectionMenuAction,
    harvesters: dict[str, BaseRDFHarvester],
) -> pl.DataFrame:
    """Fetches the catalog DataFrame corresponding to the selected source filter."""
    if action == SourceSelectionMenuAction.ALL:
        df = fetch_all_kgs(harvesters)
    elif action == SourceSelectionMenuAction.ZENODO:
        df = harvesters["Zenodo"].fetch_df()
    elif action == SourceSelectionMenuAction.LOD_CLOUD:
        df = harvesters["LOD Cloud"].fetch_df()
    elif action == SourceSelectionMenuAction.GITHUB:
        df = harvesters["GitHub"].fetch_df()
    else:
        return pl.DataFrame(schema=BaseRDFHarvester.SCHEMA)

    return _enrich_with_storage_status(df)


def _filter_selected_items(selected_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Warns before overwriting existing downloads and prompts single-file selection on multi-file datasets."""
    existing_items = [item for item in selected_items if bool(item.get("is_downloaded"))]
    new_items = [item for item in selected_items if not bool(item.get("is_downloaded"))]

    confirmed_existing = confirm_overwrite_existing(existing_items)
    combined_items = new_items + confirmed_existing
    if not combined_items:
        return []

    multi_file_items = [
        item
        for item in combined_items
        if isinstance(item.get("downloads"), list) and len(item["downloads"]) > 1
    ]
    single_file_items = [
        item
        for item in combined_items
        if not isinstance(item.get("downloads"), list) or len(item["downloads"]) <= 1
    ]

    filtered_multi = confirm_multi_file_bundle(multi_file_items)
    return single_file_items + filtered_multi


def _execute_downloads(
    items: list[dict[str, Any]],
    harvesters: dict[str, BaseRDFHarvester],
) -> None:
    """Downloads each confirmed dataset (one file per dataset) and reports live progress."""
    total_files = len(items)

    for idx, item in enumerate(items, start=1):
        source_name = str(item.get("source") or "")
        harvester = harvesters.get(source_name)
        if harvester is None:
            print(f"No harvester registered for source '{source_name}', skipping.")
            continue

        def on_progress(filename: str, bytes_done: int, total_bytes: int, file_num: int = idx) -> None:
            report_download_progress(
                filename=filename,
                current_file_idx=file_num,
                total_files=total_files,
                bytes_done=bytes_done,
                total_bytes=total_bytes if total_bytes > 0 else None,
            )

        saved_path = harvester.download_row(
            item,
            overwrite=bool(item.get("is_downloaded")),
            progress_callback=on_progress,
        )
        if saved_path:
            print(f"Saved: {saved_path}")


def handle_search_and_download() -> None:
    """Orchestrates source selection, fetching, interactive selection, confirmations, and download."""
    harvesters = _build_harvesters()
    action = show_source_selection_menu()
    catalog_df = _fetch_catalog_for_action(action, harvesters)

    if catalog_df.is_empty():
        print("No datasets found for the selected source.")
        return

    selected_df = display_downloaded_kgs(catalog_df)
    if selected_df.is_empty():
        print("No datasets selected.")
        return

    final_items = _filter_selected_items(selected_df.to_dicts())
    if not final_items:
        print("Download cancelled.")
        return

    if not confirm_final_download(final_items):
        print("Download cancelled.")
        return

    _execute_downloads(final_items, harvesters)


def handle_settings() -> None:
    """Orchestrates interactive settings updates and persists changes to .env."""
    show_settings_menu()


def main() -> None:
    """Initializes settings and runs the main interactive CLI loop."""
    settings.ensure_env_file()
    while True:
        action = show_main_menu()
        if action == MainMenuAction.LIST:
            handle_list_downloaded()
        elif action == MainMenuAction.SEARCH:
            handle_search_and_download()
        elif action == MainMenuAction.SETTINGS:
            handle_settings()
        elif action == MainMenuAction.IMPORTER:
            local_importer()


if __name__ == "__main__":
    main()