from cli.ui import show_main_menu, show_source_selection_menu, MainMenuAction, SourceSelectionMenuAction, \
    show_settings_menu, display_downloaded_kgs
from harvesters.lodcloud_rdf import LodCloudHarvester
from harvesters.zenodo_rdf import ZenodoHarvester


def handle_list_downloaded() -> None:
    """Fetches locally stored KGs and passes them to the UI display."""
    pass


def handle_search_and_download() -> None:
    """Orchestrates source selection, fetching, paginated selection, overwrite/multi-file checks, and download."""
    action = show_source_selection_menu()
    if action == SourceSelectionMenuAction.ALL:
        pass
    elif action == SourceSelectionMenuAction.ZENODO:
        zenodo_kgs = ZenodoHarvester()
        display_downloaded_kgs(zenodo_kgs.fetch_df())
    elif action == SourceSelectionMenuAction.LOD_CLOUD:
        lod_cloud_kgs = LodCloudHarvester()
        display_downloaded_kgs(lod_cloud_kgs.fetch_df())
    elif action == SourceSelectionMenuAction.GITHUB:
        pass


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