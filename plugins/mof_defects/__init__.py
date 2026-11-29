"""MOF Defect Quantification plugin (TGA Plateau + 1H NMR Integral Ratio)."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

from core.plugin_base import AppContext, PluginMetadata, ResearchPlugin
from plugins.mof_defects.widget import MofDefectsWidget


class MofDefectsPlugin(ResearchPlugin):
    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            plugin_id="mof_defects",
            name="MOF 缺陷数计算 (TGA + 1H NMR)",
            short_title="MOF 缺陷",
            category="缺陷定量",
            description="内置 UiO-66/67/68、MOF-808、NU-1000 等模板及自定义化学式 TGA 平台法，同时集成 1H NMR 峰面积比法与 TGA-NMR 联用计算。",
            version="1.0.0",
            icon_text="◈",
        )

    def create_widget(self, context: AppContext, parent: QWidget | None = None) -> QWidget:
        return MofDefectsWidget(context, parent)
