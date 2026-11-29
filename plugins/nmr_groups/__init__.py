"""Digested MOF 1H-NMR Multi-Peak Functional Group Quantification plugin."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

from core.plugin_base import AppContext, PluginMetadata, ResearchPlugin
from plugins.nmr_groups.widget import NmrGroupsWidget


class NmrGroupsPlugin(ResearchPlugin):
    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            plugin_id="nmr_groups",
            name="消解核磁氢谱 (1H-NMR) 基团定量",
            short_title="核磁基团",
            category="组成定量",
            description="根据 MOF 消解 1H-NMR 各特征峰积分面积与等效质子数，计算各有机基团/配体/客体在分子式中的准确个数，支持位点与电荷守恒反推。",
            version="1.0.0",
            icon_text="🧲",
        )

    def create_widget(self, context: AppContext, parent: QWidget | None = None) -> QWidget:
        return NmrGroupsWidget(context, parent)
