"""Stoichiometry and Equivalent Calculator plugin."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

from core.plugin_base import AppContext, PluginMetadata, ResearchPlugin
from plugins.stoichiometry.widget import StoichiometryWidget


class StoichiometryPlugin(ResearchPlugin):
    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            plugin_id="stoichiometry",
            name="物质质量与当量换算",
            short_title="质量换算",
            category="化学计量",
            description="支持中英文化学名自动识别化学式与分子量、固体/液体/溶液摩尔与质量换算及多组分当量联动。",
            version="2.0.0",
            icon_text="⚖",
        )

    def create_widget(self, context: AppContext, parent: QWidget | None = None) -> QWidget:
        return StoichiometryWidget(context, parent)
