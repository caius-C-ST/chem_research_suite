"""Application settings and centralized network access controller.

Every online feature in the suite must check ``NetworkController.enabled`` before
making any external request. Toggling network access emits a Qt signal so all
plugins immediately update their UI state.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable


class NetworkDisabledError(RuntimeError):
    """Raised when a network request is attempted while offline mode is active."""


@dataclass
class AppSettings:
    """Persistent user preferences stored as JSON."""

    network_enabled: bool = False
    last_plugin_id: str = "stoichiometry"
    window_width: int = 1280
    window_height: int = 820
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "network_enabled": self.network_enabled,
            "last_plugin_id": self.last_plugin_id,
            "window_width": self.window_width,
            "window_height": self.window_height,
            "extra": self.extra,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AppSettings":
        return cls(
            network_enabled=bool(data.get("network_enabled", False)),
            last_plugin_id=str(data.get("last_plugin_id", "stoichiometry")),
            window_width=int(data.get("window_width", 1280)),
            window_height=int(data.get("window_height", 820)),
            extra=dict(data.get("extra", {})) if isinstance(data.get("extra"), dict) else {},
        )


class SettingsStore:
    """Atomic JSON persistence for settings and local caches."""

    def __init__(self, base_dir: Path | None = None) -> None:
        if base_dir is None:
            if getattr(sys, "frozen", False):
                base_dir = Path(sys.executable).resolve().parent / "data"
            else:
                base_dir = Path(__file__).resolve().parent.parent / "data"
        self.base_dir = base_dir
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.settings_path = self.base_dir / "settings.json"
        self.cache_path = self.base_dir / "online_chemical_cache.json"

    def load_settings(self) -> AppSettings:
        if not self.settings_path.exists():
            return AppSettings()
        try:
            raw = json.loads(self.settings_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return AppSettings.from_dict(raw)
        except (OSError, ValueError):
            pass
        return AppSettings()

    def save_settings(self, settings: AppSettings) -> None:
        self._atomic_write_json(self.settings_path, settings.to_dict())

    def load_chemical_cache(self) -> dict[str, dict[str, Any]]:
        if not self.cache_path.exists():
            return {}
        try:
            raw = json.loads(self.cache_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return raw
        except (OSError, ValueError):
            pass
        return {}

    def save_chemical_cache(self, cache: dict[str, dict[str, Any]]) -> None:
        self._atomic_write_json(self.cache_path, cache)

    @staticmethod
    def _atomic_write_json(path: Path, payload: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(path.suffix + ".tmp")
        tmp_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(tmp_path, path)


class NetworkController:
    """Global switch governing all outbound network access.

    Uses plain Python callbacks so core modules remain testable without a Qt
    event loop, while GUI components can subscribe cleanly.
    """

    def __init__(self, initial_enabled: bool = False) -> None:
        self._enabled = bool(initial_enabled)
        self._listeners: list[Callable[[bool], None]] = []

    @property
    def enabled(self) -> bool:
        return self._enabled

    def set_enabled(self, enabled: bool) -> None:
        new_state = bool(enabled)
        if new_state == self._enabled:
            return
        self._enabled = new_state
        for callback in list(self._listeners):
            callback(self._enabled)

    def toggle(self) -> bool:
        self.set_enabled(not self._enabled)
        return self._enabled

    def require_enabled(self) -> None:
        if not self._enabled:
            raise NetworkDisabledError("联网功能已关闭，当前处于纯离线模式。")

    def subscribe(self, callback: Callable[[bool], None]) -> None:
        if callback not in self._listeners:
            self._listeners.append(callback)

    def unsubscribe(self, callback: Callable[[bool], None]) -> None:
        if callback in self._listeners:
            self._listeners.remove(callback)
