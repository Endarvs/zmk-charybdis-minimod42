"""Configuration manager for Charybdis Helper.
Persists user preferences, live trackball settings, and BRM timings to config.json.
"""

from __future__ import annotations
import json
from pathlib import Path
from typing import Any, Dict

CONFIG_DIR = Path(__file__).resolve().parent.parent
CONFIG_FILE = CONFIG_DIR / "config.json"

DEFAULT_CONFIG: Dict[str, Any] = {
    "app": {
        "start_minimized": False,
        "notify_low_battery": True,
        "low_battery_threshold": 15,
        "swap_battery_sides": False,
        "theme": "dark",
        "color_theme": "blue",
    },
    "connection": {
        "auto_detect": True,
        "port": "AUTO",
        "baudrate": 115200,
    },
    "trackball": {
        "enabled": True,
        "manual_mode": False,
        "sens_multiplier": 1.50,   # 0.10x .. 5.00x (at 3200 CPI sensor)
        "min_accel_factor": 0.45,  # 0.10x .. 1.50x
        "max_accel_factor": 4.0,   # 1.0x .. 8.0x
        "vibration_idle_ms": 350,  # 0 .. 1000 ms typing guard
        "activation_px": 5,        # 1 .. 25 px movement threshold before Auto-Mouse
        "scroll_speed": 1.0,       # 0.3x .. 3.5x
        "scroll_invert": False,
        "snipe_ratio": 3,          # 2, 3, or 4 (1:2, 1:3, 1:4)
    },
    "brm": {
        "tapping_term_ms": 185,
        "require_prior_idle_ms": 125,
        "quick_tap_ms": 175,
        "bilateral_enabled": True,
        "hold_while_undecided": False,
    },
}


class ConfigManager:
    """Manages reading and writing application configuration."""

    def __init__(self, file_path: Path = CONFIG_FILE) -> None:
        self.file_path = file_path
        self._config: Dict[str, Any] = {}
        self.load()

    def load(self) -> Dict[str, Any]:
        if not self.file_path.exists():
            self._config = json.loads(json.dumps(DEFAULT_CONFIG))
            self.save()
            return self._config

        try:
            with open(self.file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            merged = json.loads(json.dumps(DEFAULT_CONFIG))
            for section, values in data.items():
                if isinstance(values, dict) and section in merged:
                    merged[section].update(values)
                else:
                    merged[section] = values
            self._config = merged
        except Exception:
            self._config = json.loads(json.dumps(DEFAULT_CONFIG))
            self.save()

        return self._config

    def save(self) -> None:
        try:
            with open(self.file_path, "w", encoding="utf-8") as f:
                json.dump(self._config, f, indent=4, ensure_ascii=False)
        except Exception as e:
            print(f"[ConfigManager] Error saving config: {e}")

    def get(self, section: str, key: str, default: Any = None) -> Any:
        return self._config.get(section, {}).get(key, default)

    def set(self, section: str, key: str, value: Any) -> None:
        if section not in self._config:
            self._config[section] = {}
        self._config[section][key] = value
        self.save()

    def get_section(self, section: str) -> Dict[str, Any]:
        return self._config.get(section, {}).copy()

    def update_section(self, section: str, values: Dict[str, Any]) -> None:
        if section not in self._config:
            self._config[section] = {}
        self._config[section].update(values)
        self.save()


# Global singleton instance
config_mgr = ConfigManager()
