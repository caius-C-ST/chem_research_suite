"""ChemLab Studio — Modular Scientific Research Plugin Workbench."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

# Ensure project root is on sys.path when launched directly
ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.chemical_resolver import ChemicalResolver
from core.plugin_base import AppContext, PluginRegistry, ResearchPlugin
from core.settings import NetworkController, SettingsStore
from core.theme import build_stylesheet
from core.version import APP_NAME, APP_SUBTITLE, APP_VERSION, RELEASE_DATE, format_about_text
from plugins.bet_analysis import BetAnalysisPlugin
from plugins.mof_defects import MofDefectsPlugin
from plugins.nmr_groups import NmrGroupsPlugin
from plugins.stoichiometry import StoichiometryPlugin


class MainWindow(QMainWindow):
    """Plugin host window with sidebar navigation and global network toggle."""

    def __init__(self, registry: PluginRegistry) -> None:
        super().__init__()
        self.registry = registry
        self.settings_store = SettingsStore()
        self.settings = self.settings_store.load_settings()
        self.network = NetworkController(initial_enabled=self.settings.network_enabled)
        self.chemical_resolver = ChemicalResolver(self.network, self.settings_store)

        self.ctx = AppContext(
            settings_store=self.settings_store,
            settings=self.settings,
            network=self.network,
            chemical_resolver=self.chemical_resolver,
            notify_status=self.show_status,
        )

        self._nav_buttons: dict[str, QPushButton] = {}
        self._plugin_pages: dict[str, QWidget] = {}
        self._active_plugin_id: str | None = None

        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION} — {APP_SUBTITLE}")
        self.resize(self.settings.window_width, self.settings.window_height)
        self.setMinimumSize(1020, 680)

        self._build_ui()
        self._load_plugins()
        self.network.subscribe(self._on_network_state_changed)
        self._refresh_network_button(self.network.enabled)

        initial_pid = self.settings.last_plugin_id
        if initial_pid not in self._plugin_pages and self.registry.all_plugins():
            initial_pid = self.registry.all_plugins()[0].metadata.plugin_id
        if initial_pid:
            self.activate_plugin(initial_pid)

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("AppRoot")
        self.setCentralWidget(root)

        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Left navigation rail
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(215)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(14, 18, 14, 16)
        sb_lay.setSpacing(6)

        brand_title = QLabel(f"{APP_NAME}  v{APP_VERSION}")
        brand_title.setObjectName("BrandTitle")
        brand_sub = QLabel("科研多功能集成插件工作台")
        brand_sub.setObjectName("BrandSubtitle")
        sb_lay.addWidget(brand_title)
        sb_lay.addWidget(brand_sub)
        sb_lay.addSpacing(18)

        self.nav_container = QVBoxLayout()
        self.nav_container.setSpacing(6)
        sb_lay.addLayout(self.nav_container)
        sb_lay.addStretch(1)

        catalog_cnt = len(self.chemical_resolver.catalog_entries)
        footer_lbl = QLabel(
            f"版本：v{APP_VERSION} ({RELEASE_DATE})\n"
            f"离线词库：{catalog_cnt} 种试剂 | 模块：{len(self.registry.all_plugins())} 个"
        )
        footer_lbl.setObjectName("BrandSubtitle")
        footer_lbl.setWordWrap(True)
        sb_lay.addWidget(footer_lbl)

        about_btn = QPushButton(f"  ⓘ   版本与更新日志 (v{APP_VERSION})")
        about_btn.setObjectName("NavButton")
        about_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        about_btn.clicked.connect(self._show_about_dialog)
        sb_lay.addWidget(about_btn)

        outer.addWidget(sidebar)

        # Right content area
        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(0)

        # Top header bar with page title + active network ON/OFF toggle
        topbar = QFrame()
        topbar.setObjectName("TopBar")
        topbar.setFixedHeight(64)
        tb_lay = QHBoxLayout(topbar)
        tb_lay.setContentsMargins(18, 8, 18, 8)
        tb_lay.setSpacing(12)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        self.page_title_lbl = QLabel("")
        self.page_title_lbl.setObjectName("PageTitle")
        self.page_desc_lbl = QLabel("")
        self.page_desc_lbl.setObjectName("PageSubtitle")
        title_col.addWidget(self.page_title_lbl)
        title_col.addWidget(self.page_desc_lbl)
        tb_lay.addLayout(title_col, 1)

        # Explicit Network ON/OFF toggle
        self.network_btn = QPushButton()
        self.network_btn.setObjectName("NetworkToggle")
        self.network_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.network_btn.setToolTip("主动开启或关闭程序的全部联网功能（关闭时严格纯离线运行，不发起任何网络请求）")
        self.network_btn.clicked.connect(self._toggle_network)
        tb_lay.addWidget(self.network_btn)

        right_col.addWidget(topbar)

        self.stack = QStackedWidget()
        right_col.addWidget(self.stack, 1)

        outer.addLayout(right_col, 1)

        # Status bar
        status_bar = QStatusBar()
        self.setStatusBar(status_bar)
        self.status_label = QLabel("就绪")
        status_bar.addWidget(self.status_label, 1)

    def _load_plugins(self) -> None:
        for plugin in self.registry.all_plugins():
            meta = plugin.metadata
            btn = QPushButton(f"  {meta.icon_text}   {meta.short_title}")
            btn.setObjectName("NavButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(f"{meta.name}\n{meta.description}")
            btn.clicked.connect(lambda _=False, pid=meta.plugin_id: self.activate_plugin(pid))
            self.nav_container.addWidget(btn)
            self._nav_buttons[meta.plugin_id] = btn

            widget = plugin.create_widget(self.ctx, self)
            self.stack.addWidget(widget)
            self._plugin_pages[meta.plugin_id] = widget

    def activate_plugin(self, plugin_id: str) -> None:
        plugin: ResearchPlugin | None = self.registry.get(plugin_id)
        if plugin is None or plugin_id not in self._plugin_pages:
            return
        if self._active_plugin_id and self._active_plugin_id != plugin_id:
            prev = self.registry.get(self._active_plugin_id)
            if prev:
                prev.on_deactivated()

        self._active_plugin_id = plugin_id
        self.settings.last_plugin_id = plugin_id
        self.stack.setCurrentWidget(self._plugin_pages[plugin_id])
        plugin.on_activated()

        self.page_title_lbl.setText(plugin.metadata.name)
        self.page_desc_lbl.setText(plugin.metadata.description)

        for pid, btn in self._nav_buttons.items():
            btn.setProperty("active", "true" if pid == plugin_id else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _toggle_network(self) -> None:
        enabled = self.network.toggle()
        self.settings.network_enabled = enabled
        self.settings_store.save_settings(self.settings)

    def _on_network_state_changed(self, enabled: bool) -> None:
        self._refresh_network_button(enabled)
        if enabled:
            self.show_status("联网功能已开启：离线词库未命中时将自动通过 PubChem 查询并写入本地缓存", False)
        else:
            self.show_status("联网功能已关闭：程序当前处于严格纯离线模式，不会发起任何网络请求", False)

    def _refresh_network_button(self, enabled: bool) -> None:
        self.network_btn.setProperty("online", "true" if enabled else "false")
        self.network_btn.setText("● 联网功能：已开启" if enabled else "○ 联网功能：已关闭（纯离线）")
        self.network_btn.style().unpolish(self.network_btn)
        self.network_btn.style().polish(self.network_btn)

    def show_status(self, message: str, is_error: bool = False) -> None:
        color = "#B54A44" if is_error else "#4A5A51"
        self.status_label.setStyleSheet(f"color: {color}; font-weight: {'600' if is_error else '400'};")
        self.status_label.setText(message)

    def _show_about_dialog(self) -> None:
        QMessageBox.information(
            self,
            f"关于 {APP_NAME} v{APP_VERSION}",
            format_about_text(),
        )

    def closeEvent(self, event) -> None:
        self.settings.window_width = self.width()
        self.settings.window_height = self.height()
        self.settings.network_enabled = self.network.enabled
        self.settings_store.save_settings(self.settings)
        super().closeEvent(event)


def build_default_registry() -> PluginRegistry:
    registry = PluginRegistry()
    registry.register(StoichiometryPlugin())
    registry.register(BetAnalysisPlugin())
    registry.register(MofDefectsPlugin())
    registry.register(NmrGroupsPlugin())
    return registry


def _resolve_icon_path() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS")) / "assets" / "app_icon.ico"
    return ROOT_DIR / "assets" / "app_icon.ico"


def main() -> int:
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ChemLabStudio.Workbench.1")
        except Exception:
            pass

    app = QApplication(sys.argv)
    icon_path = _resolve_icon_path()
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    app.setStyleSheet(build_stylesheet())
    win = MainWindow(build_default_registry())
    if icon_path.exists():
        win.setWindowIcon(QIcon(str(icon_path)))
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
