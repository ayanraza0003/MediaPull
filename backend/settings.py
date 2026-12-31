import json
from pathlib import Path

from backend.utils import get_app_data_dir, get_default_download_dir

DEFAULT_SETTINGS = {
    "download_folder": "",
    "theme": "light",
    "appearance": "light",
    "default_mode": "video",
    "audio_bitrate": "192",
    "cookies_browser": "",
    "cookies_file": "",
}


class SettingsManager:
    def __init__(self, config_path: Path | None = None):
        self.config_file = config_path or (get_app_data_dir() / "config.json")
        self.settings = self.load()

    def load(self) -> dict:
        data = dict(DEFAULT_SETTINGS)

        if self.config_file.exists():
            try:
                with open(self.config_file, "r", encoding="utf-8") as file:
                    loaded = json.load(file)
                if isinstance(loaded, dict):
                    data.update(loaded)
            except (OSError, json.JSONDecodeError):
                pass

        return data

    def save(self) -> None:
        try:
            self.config_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.config_file, "w", encoding="utf-8") as file:
                json.dump(self.settings, file, indent=4)
        except OSError:
            pass

    def get(self, key: str, default=None):
        return self.settings.get(key, default)

    def set(self, key: str, value) -> None:
        self.settings[key] = value
        self.save()

    def get_download_folder(self) -> str:
        saved = self.get("download_folder", "")
        if saved and Path(saved).exists():
            return saved
        return str(get_default_download_dir())
