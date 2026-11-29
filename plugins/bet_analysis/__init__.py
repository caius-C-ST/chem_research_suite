"""BET Specific Surface Area & Rouquerol Consistency Analysis plugin."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

from core.plugin_base import AppContext, PluginMetadata, ResearchPlugin
from plugins.bet_analysis.widget import BetAnalysisWidget


class BetAnalysisPlugin(ResearchPlugin):
    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            plugin_id="bet_analysis",
            name="BET 比表面积与 Rouquerol 分析",
            short_title="BET 计算",
            category="孔结构表征",
            description="基于 Rouquerol-Osterrieth 5项一致性判据自动筛选最佳 BET 线性区，支持多格式仪器数据导入、交互式选点与图表/报告导出。",
            version="1.0.0",
            icon_text="📈",
        )

    def create_widget(self, context: AppContext, parent: QWidget | None = None) -> QWidget:
        return BetAnalysisWidget(context, parent)
