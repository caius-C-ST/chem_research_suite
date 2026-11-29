"""Modular plugin interface and registry for ChemLab Studio."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Callable

from PySide6.QtWidgets import QWidget

from core.chemical_resolver import ChemicalResolver
from core.settings import AppSettings, NetworkController, SettingsStore


@dataclass
class AppContext:
    """Shared services injected into every plugin."""

    settings_store: SettingsStore
    settings: AppSettings
    network: NetworkController
    chemical_resolver: ChemicalResolver
    notify_status: Callable[[str, bool], None]


@dataclass(frozen=True)
class PluginMetadata:
    """Descriptive metadata shown in the navigation rail and plugin manager."""

    plugin_id: str
    name: str
    short_title: str
    category: str
    description: str
    version: str = "1.0.0"
    icon_text: str = "◆"


class ResearchPlugin(ABC):
    """Base contract for every research tool plugin."""

    @property
    @abstractmethod
    def metadata(self) -> PluginMetadata:
        """Return static metadata for this plugin."""

    @abstractmethod
    def create_widget(self, context: AppContext, parent: QWidget | None = None) -> QWidget:
        """Instantiate and return the plugin's main Qt widget."""

    def on_activated(self) -> None:
        """Called when the user switches to this plugin."""

    def on_deactivated(self) -> None:
        """Called when the user switches away from this plugin."""


class PluginRegistry:
    """Ordered registry of available research plugins."""

    def __init__(self) -> None:
        self._plugins: dict[str, ResearchPlugin] = {}

    def register(self, plugin: ResearchPlugin) -> None:
        pid = plugin.metadata.plugin_id
        if pid in self._plugins:
            raise ValueError(f"Duplicate plugin_id: {pid}")
        self._plugins[pid] = plugin

    def all_plugins(self) -> list[ResearchPlugin]:
        return list(self._plugins.values())

    def get(self, plugin_id: str) -> ResearchPlugin | None:
        return self._plugins.get(plugin_id)
