from pydantic import Field, HttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    github_token: str = Field(default="")
    zenodo_token: str = Field(default="")
    github_limit: int = Field(default=5)
    zenodo_limit: int = Field(default=900)
    lodcloud_limit: int = Field(default=1500)
    lodcloud_catalog_url: HttpUrl = Field(default=HttpUrl("https://lod-cloud.net/lod-data.json"))
    graph_size_limit: int = Field(default=2048)
    page_size: int = Field(default=10)
    download_dir: str = Field(default="./downloads")
    database_url: str = Field(default="sqlite:///lodestar_metadata.db")
    file_types: list[str] = Field(default=["ttl", "nt", "nq", "trig", "n3"])


def ensure_env_file(env_path: str = ".env", interactive_prompt_fn=None) -> None:
    """Creates or updates the .env file with missing environment variables."""
    ...


def update_env_variable(key: str, value: str, env_path: str = ".env") -> None:
    """Persists or updates a single key-value pair in the .env file."""
    ...


settings: AppSettings = AppSettings()