# Changelog

All notable changes to **ChemLab Studio** are documented in this file.

## [v1.3.0] - 2026-11-29

### Added
- **BET 单张图片与批量导出**：支持单独导出吸附等温线、Rouquerol 曲线、BET 线性拟合、合格候选区分布图（300 DPI PNG / PDF / SVG），以及一键批量导出全部 4 张独立图。
- **Origin 绘图数据导出 (`.txt`)**：支持单独或批量导出标准 3 行表头（Long Name / Units / Comments）制表符分隔 `.txt` 数据，可直接拖入 Origin / OriginPro 作图并自动分离全谱与选定线性区列。
- **统一版本号与更新日志系统**：新增 `core/version.py` 单一版本源、侧边栏版本徽标、「关于与更新日志」弹窗，以及 Windows `.exe` 文件属性版本号自动写入。

## [v1.2.0] - 2026-11-28

### Added & Fixed
- **旧版 `.xls` 与多仪器报表兼容**：集成 `xlrd` 支持 Excel 97–2003 二进制 `.xls` 与文本伪装 `.xls`，精准识别贝士德 (`BSD-PM1` `∑V(STP)/(ml/g)`) 与 Micromeritics 多段报表并排除 `P/bar` 列干扰。
- **超微孔 PCHIP 插值精度升级**：使用纯 NumPy 实现 Fritsch–Carlson 保单调三次 Hermite 插值 + 二分求根，解决超微孔材料低压大跨度拐点线性弦截误差问题。
- **专属应用图标**：绘制并嵌入多分辨率 `assets/app_icon.ico`（256px–16px）。

## [v1.1.0] - 2026-11-28

### Added
- **消解核磁氢谱 (`1H-NMR`) 基团定量插件**：支持多特征峰积分计算分子式基团个数，并提供互补配位位点与抗衡离子电荷守恒反推（内置 *Chem. Sci.* 2026 CCEG-1 示例）。
- **无黑框 `.exe` 打包**：支持 PyInstaller `--windowed` 无 CMD 窗口独立运行。

## [v1.0.0] - 2026-11-28

### Added
- 模块化插件工作台架构与右上角主动可控全局联网开关（默认关闭、严格纯离线）。
- 物质质量与当量换算插件（内置 110+ 中英文与缩写试剂词库自动识别填充化学式/分子量/液体密度，可选 PubChem 在线补全与本地缓存）。
- BET 比表面积与 Rouquerol 一致性判据筛选插件。
- MOF 缺陷数计算插件（通用可配置 TGA 平台法 + `1H-NMR` 峰面积比法及联用拆分）。
