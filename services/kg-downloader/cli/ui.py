from enum import StrEnum
import polars as pl
from config import settings
from cli.seletor import DatasetSelectorUI
from collections.abc import Callable
from InquirerPy import inquirer
from InquirerPy.base.control import Choice
from storage import KGStorageRepository

class MainMenuAction(StrEnum):
    LIST = "list"
    SEARCH = "search"
    SETTINGS = "settings"

class SourceSelectionMenuAction(StrEnum):
    ALL = "all"
    ZENODO = "zenodo"
    LOD_CLOUD = "lod_cloud"
    GITHUB = "github"


def show_main_menu() -> MainMenuAction:
    """
    Displays the top-level menu with 3 options:
    1) List downloaded KG
    2) Search KG to Download
    3) Settings
    """
    settings.ensure_env_file()
    action = (
        inquirer.select(
            message="Select an action:",
            choices=[
                Choice(name="List downloaded KG", value="list"),
                Choice(name="Search KG to Download", value="search"),
                Choice(name="Settings", value="settings"),
            ],
        ).execute()
    )
    return MainMenuAction(action)


def show_source_selection_menu() -> str:
    """
    Displays the source filter menu after selecting 'Search KG to Download':
    1) All
    2) Zenodo
    3) LOD Cloud
    4) GitHub
    """
    action = (
        inquirer.select(
            message="Select an action:",
            choices=[
                Choice(name="All", value="all"),
                Choice(name="Zenodo", value="zenodo"),
                Choice(name="LOD Cloud", value="lod_cloud"),
                Choice(name="GitHub", value="github"),
            ],
        ).execute()
    )
    return SourceSelectionMenuAction(action)



def update_github_token() -> None:
    current = settings.github_token
    masked = f"{current[:4]}***" if len(current) > 4 else ("***" if current else "<empty>")
    print(f"Current GitHub Token: {masked}")
    value = inquirer.secret(message="Enter GitHub Token (leave empty to keep):").execute()
    if value.strip():
        settings.update_env_variable("github_token", value)


def update_zenodo_token() -> None:
    current = settings.zenodo_token
    masked = f"{current[:4]}***" if len(current) > 4 else ("***" if current else "<empty>")
    print(f"Current Zenodo Token: {masked}")
    value = inquirer.secret(message="Enter Zenodo Token (leave empty to keep):").execute()
    if value.strip():
        settings.update_env_variable("zenodo_token", value)


def update_github_limit() -> None:
    current = settings.github_limit
    print(f"Current GitHub Limit: {current}")
    raw = inquirer.text(message="Enter GitHub Limit (leave empty to keep):").execute()
    if raw.strip():
        settings.update_env_variable("github_limit", int(raw))


def update_zenodo_limit() -> None:
    current = settings.zenodo_limit
    print(f"Current Zenodo Limit: {current}")
    raw = inquirer.text(message="Enter Zenodo Limit (leave empty to keep):").execute()
    if raw.strip():
        settings.update_env_variable("zenodo_limit", int(raw))


def update_lodcloud_limit() -> None:
    current = settings.lodcloud_limit
    print(f"Current LOD Cloud Limit: {current}")
    raw = inquirer.text(message="Enter LOD Cloud Limit (leave empty to keep):").execute()
    if raw.strip():
        settings.update_env_variable("lodcloud_limit", int(raw))


def update_lodcloud_catalog_url() -> None:
    current = settings.lodcloud_catalog_url
    print(f"Current LOD Cloud Catalog URL: {current}")
    value = inquirer.text(message="Enter LOD Cloud Catalog URL (leave empty to keep):").execute()
    if value.strip():
        settings.update_env_variable("lodcloud_catalog_url", value)


def update_graph_size_limit() -> None:
    current = settings.graph_size_limit
    print(f"Current Graph Size Limit: {current}")
    raw = inquirer.text(message="Enter Graph Size Limit (leave empty to keep):").execute()
    if raw.strip():
        settings.update_env_variable("graph_size_limit", int(raw))


def update_page_size() -> None:
    current = settings.page_size
    print(f"Current Page Size: {current}")
    raw = inquirer.text(message="Enter Page Size (leave empty to keep):").execute()
    if raw.strip():
        settings.update_env_variable("page_size", int(raw))


def update_download_dir() -> None:
    current = settings.download_dir
    print(f"Current Download Directory: {current}")
    value = inquirer.text(message="Enter Download Directory (leave empty to keep):").execute()
    if value.strip():
        settings.update_env_variable("download_dir", value)


def update_database_url() -> None:
    current = settings.database_url
    print(f"Current Database URL: {current}")
    value = inquirer.text(message="Enter Database URL (leave empty to keep):").execute()
    if value.strip():
        settings.update_env_variable("database_url", value)


def update_file_types() -> None:
    current = settings.file_types
    print(f"Current File Types: {', '.join(current)}")
    raw = inquirer.text(message="Enter File Types (comma-separated, leave empty to keep):").execute()
    if raw.strip():
        value = [item.strip() for item in raw.split(",") if item.strip()]
        settings.update_env_variable("file_types", value)


def show_settings_menu() -> None:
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
            Choice(name="Back", value=None),
        ],
    ).execute()

    if action is None:
        show_main_menu()
        return

    action()


def display_downloaded_kgs(downloaded_items: pl.DataFrame) -> pl.DataFrame:
    """Renders a formatted list/table of already downloaded KGs."""
    return DatasetSelectorUI(page_size=20, max_lod_size_mb=settings.graph_size_limit).select(downloaded_items)

def display_local_kg_list():
    repo = KGStorageRepository()
    items = repo.list_downloaded_kgs()
    if not items:
        print('No KGs downloaded yet')
    else:
        print('Repository Source | SPARQL Endpoint | Downloaded')
        for item in items:
            print(item)

def paginated_dataset_selector(datasets: list[dict], page_size: int = 10) -> list[dict]:
    """
    Paginated interactive multi-select UI supporting:
    - Next / Previous page navigation
    - Pre-selected default items
    - Visual indicator for already-downloaded items (manual selection triggers overwrite)
    """
    pass


def confirm_overwrite_existing(existing_items: list[dict]) -> list[dict]:
    """Asks user confirmation to overwrite manually selected items that are already downloaded."""
    pass


def confirm_multi_file_bundle(multi_file_items: list[dict]) -> list[dict]:
    """Prompts confirmation or granular filtering when a dataset contains multiple files (e.g., Zenodo)."""
    pass


def confirm_final_download(items: list[dict]) -> bool:
    """Displays total file count and aggregate size in MB before starting downloads."""
    pass


def report_download_progress(filename: str, current_file_idx: int, total_files: int, bytes_done: int, total_bytes: int | None) -> None:
    """Provides real-time terminal feedback during single and multi-file downloads."""
    pass