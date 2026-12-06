import polars as pl
from cli.ui import show_main_menu, show_source_selection_menu, MainMenuAction, SourceSelectionMenuAction, \
    show_settings_menu, display_downloaded_kgs, display_local_kg_list
from harvesters.lodcloud_rdf import LodCloudHarvester
from harvesters.zenodo_rdf import ZenodoHarvester
from harvesters.github_rdf import GitHubHarvester


def handle_list_downloaded() -> None:
    """Fetches locally stored KGs and passes them to the UI display."""
    display_local_kg_list()


def fetch_all_kgs() -> pl.DataFrame:
    """Fetches and merges Knowledge Graphs from all harvesters, deduplicating by title."""
    harvesters = [
        LodCloudHarvester(),
        ZenodoHarvester(),
        GitHubHarvester(),
    ]
    dfs = [h.fetch_df() for h in harvesters]
    return (
        pl.concat(dfs, how="vertical")
        .with_columns(
            pl.col("record_title")
            .str.strip_chars()
            .str.to_lowercase()
            .alias("_title_key")
        )
        .unique(subset=["_title_key"], keep="first", maintain_order=True)
        .drop("_title_key")
    )


def handle_search_and_download() -> None:
    """Orchestrates source selection, fetching, paginated selection, overwrite/multi-file checks, and download."""
    action = show_source_selection_menu()
    if action == SourceSelectionMenuAction.ALL:
        display_downloaded_kgs(fetch_all_kgs())
    elif action == SourceSelectionMenuAction.ZENODO:
        zenodo_kgs = ZenodoHarvester()
        display_downloaded_kgs(zenodo_kgs.fetch_df())
    elif action == SourceSelectionMenuAction.LOD_CLOUD:
        lod_cloud_kgs = LodCloudHarvester()
        display_downloaded_kgs(lod_cloud_kgs.fetch_df())
    elif action == SourceSelectionMenuAction.GITHUB:
        github_kgs = GitHubHarvester()
        display_downloaded_kgs(github_kgs.fetch_df())


def handle_settings() -> None:
    """Orchestrates interactive settings updates and persists changes to .env."""
    show_settings_menu()


def main() -> None:
    """Initializes settings, storage, and harvesters, then runs the main interactive CLI loop."""
    while True:
        enum = show_main_menu()
        if enum == MainMenuAction.LIST:
            handle_list_downloaded()
        elif enum == MainMenuAction.SEARCH:
            handle_search_and_download()
        elif enum == MainMenuAction.SETTINGS:
            handle_settings()
        exit()

main()