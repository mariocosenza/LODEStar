class KGStorageRepository:
    def __init__(self, download_dir: str = "downloads", database_url: str = "") -> None:
        pass

    def list_downloaded_kgs(self) -> list[dict]:
        """Returns metadata and local paths for all previously downloaded KGs."""
        pass

    def mark_downloaded_status(self, fetched_items: list[dict]) -> list[dict]:
        """Enriches fetched items with `is_downloaded` and default `preselected` flags."""
        pass

    def save_record(self, item: dict, local_path: str) -> None:
        """Saves or updates a downloaded dataset record in storage."""
        pass