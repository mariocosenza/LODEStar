import json
from pathlib import Path
from pydantic import Field, HttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict

EnvValue = str | int | float | bool | HttpUrl | list[str] | dict[str, str] | None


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
    lodcloud_catalog_url: HttpUrl = Field(
        default=HttpUrl("https://lod-cloud.net/lod-data.json")
    )
    graph_size_limit: int = Field(default=2048)
    page_size: int = Field(default=10)
    download_dir: str = Field(default="./downloads")
    gcp_project_id: str = Field(default="your-gcp-project-id")
    database_url: str = Field(default="sqlite:///lodestar_metadata.db")
    file_types: list[str] = Field(default=["ttl", "nt", "nq", "trig", "n3"])



    @staticmethod
    def _format_line(key: str, value: EnvValue) -> str:
        if isinstance(value, (list, dict)):
            return f"{key}='{json.dumps(value)}'"
        val = "" if value is None else str(value)
        return f'{key}="{val}"'


    def ensure_env_file(self, env_path: str | Path = ".env") -> Path:
        path = Path(env_path)
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            lines = [
                self._format_line(name.upper(), field.get_default(call_default_factory=True))
                for name, field in AppSettings.model_fields.items()
            ]
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path


    def update_env_variable(self,
        key: str, value: EnvValue, env_path: str | Path = ".env"
    ) -> None:
        if key.lower() not in AppSettings.model_fields:
            raise KeyError(f"'{key}' is not a valid setting in AppSettings.")

        path = self.ensure_env_file(env_path)
        env_key = key.upper()
        new_line = self._format_line(env_key, value)

        lines = path.read_text(encoding="utf-8").splitlines()
        updated = False

        for i, line in enumerate(lines):
            if line.lstrip().startswith(f"{env_key}="):
                lines[i] = new_line
                updated = True
                break

        if not updated:
            lines.append(new_line)

        path.write_text("\n".join(lines) + "\n", encoding="utf-8")


settings: AppSettings = AppSettings()