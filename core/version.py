"""Single source of truth for ChemLab Studio versioning and release history.

When releasing a new version, update ``APP_VERSION`` and ``RELEASE_DATE`` here,
and prepend an entry to ``VERSION_HISTORY``. Window titles, sidebar badges,
exported reports, and Windows EXE file properties all read from this module.
"""

from __future__ import annotations

APP_NAME = "ChemLab Studio"
APP_SUBTITLE = "多功能科研集成插件工作台"
APP_VERSION = "1.3.0"
RELEASE_DATE = "2026-11-29"

# Tuple of (major, minor, patch, build) used for Windows PE VersionInfo
VERSION_TUPLE: tuple[int, int, int, int] = tuple(
    int(part) for part in (APP_VERSION.split(".") + ["0", "0", "0"])[:4]
)  # type: ignore[assignment]

VERSION_HISTORY: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "v1.3.0",
        "2026-11-29",
        (
            "BET 模块新增单张独立高清图片导出（PNG/PDF/SVG）与一键批量导出 4 张独立图",
            "BET 模块新增 Origin / OriginPro 标准 3 行表头制表符 .txt 绘图数据导出",
            "引入全局统一版本号管理、更新日志弹窗与 Windows EXE 文件版本属性写入",
        ),
    ),
    (
        "v1.2.0",
        "2026-11-28",
        (
            "BET 解析器原生支持旧版二进制 .xls 及多工作表/多段仪器报表（Micromeritics、贝士德 BSD-PM1 等）",
            "引入纯 NumPy Fritsch–Carlson 保单调三次 Hermite 插值 (PCHIP)，精准计算超微孔低压拐点",
            "设计并嵌入多尺寸高清专属程序图标 (app_icon.ico)",
        ),
    ),
    (
        "v1.1.0",
        "2026-11-28",
        (
            "新增第 4 个插件：消解核磁氢谱 (1H-NMR) 多峰基团定量与互补位点/电荷守恒反推",
            "新增无控制台窗口 (runw.exe) 独立可执行程序打包支持",
        ),
    ),
    (
        "v1.0.0",
        "2026-11-28",
        (
            "搭建模块化科研插件架构与主动可控的全局联网开关（默认严格纯离线）",
            "上线物质质量与当量换算插件（内置 110+ 中英文试剂离线词库自动填充化学式 + PubChem 可选缓存）",
            "上线 BET 比表面积 Rouquerol 五项一致性判据分析插件与 MOF 缺陷数 (TGA + 1H NMR) 计算插件",
        ),
    ),
)


def format_about_text() -> str:
    """Format human-readable version and changelog text for the About dialog."""
    lines = [
        f"{APP_NAME}  v{APP_VERSION}  ({RELEASE_DATE})",
        f"{APP_SUBTITLE}",
        "",
        "================ 版本更新记录 ================",
    ]
    for ver, date_str, items in VERSION_HISTORY:
        lines.append(f"\n■ {ver} ({date_str})")
        for item in items:
            lines.append(f"  • {item}")
    return "\n".join(lines)
