from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(slots=True)
class AppConfig:
    hotkey: str = "ctrl+alt+a"
    save_dir: str = "captures"
    auto_save: bool = False
    default_opacity: float = 1.0
    launch_on_startup: bool = False
    play_sound: bool = False


class ConfigManager:
    def __init__(self, config_path: Path) -> None:
        self.config_path = config_path

    def load(self) -> AppConfig:
        if not self.config_path.exists():
            config = AppConfig()
            self.save(config)
            return config

        data = json.loads(self.config_path.read_text(encoding="utf-8"))
        if data.get("hotkey") == "ctrl+shift+a":
            data["hotkey"] = AppConfig.hotkey
        defaults = asdict(AppConfig())
        defaults.update(data)
        return AppConfig(**defaults)

    def save(self, config: AppConfig) -> None:
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(
            json.dumps(asdict(config), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
