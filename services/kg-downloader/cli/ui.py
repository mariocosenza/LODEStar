from enum import StrEnum
import polars as pl
from InquirerPy import inquirer
from InquirerPy.base.control import Choice
from config import settings
from cli.seletor import DatasetSelectorUI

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



def show_settings_menu() -> dict:
    """Displays interactive settings screen to view/update API keys (GitHub, Zenodo) and limits."""
    pass


def ask_missing_env(env_key: str, description: str) -> str:
    """Prompts for a missing environment variable at startup."""
    pass


def display_downloaded_kgs(downloaded_items: pl.DataFrame) -> pl.DataFrame:
    """Renders a formatted list/table of already downloaded KGs."""
    return DatasetSelectorUI(page_size=20, max_lod_size_mb=settings.graph_size_limit).select(downloaded_items)


def _format_paginated_choice(item: dict, is_selected: bool) -> list[tuple[str, str]]:
    """Formats a single row showing source, filename, size, [DOWNLOADED] badge, and selection state."""
    pass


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