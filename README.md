# ChemLab Studio — 多功能科研集成插件工作台 (`v1.3.0`)

一款基于 **PySide6** 与模块化插件架构全新编写的桌面科研工作台，集成了化学计量与当量换算、BET 比表面积（Rouquerol-Osterrieth 5 项一致性判据）分析、MOF 缺陷数定量（TGA 平台法 + 1H NMR 峰面积比法）以及消解核磁多峰基团定量。

> **版本管理说明**：全局版本号唯一数据源位于 `core/version.py`（`APP_VERSION`），历史变更见 `CHANGELOG.md`。每次升级只需修改 `core/version.py` 并运行 `build_exe.ps1`，窗口标题栏、侧边栏关于弹窗、导出报告及 `.exe` 文件属性版本号均会自动同步。
## 📥 免安装 Windows 可执行版 (`.exe`) 下载说明

如果你不想配置 Python 环境，可以直接下载打包好的 Windows 免安装绿色版：

1. 点击右侧边栏的 **Releases**，或直接点击此处跳转 👉 **[下载最新版本 ChemLab Studio (Windows x64)](../../releases/latest)**
2. 在页面底部的 **Assets（附件）** 栏中，点击下载 `ChemLabStudio-v1.3.0-Win64.zip`（请勿只下载源码 Source code）。
3. 下载完成后，**将整个压缩包完整解压**到任意文件夹（注意：请勿不解压直接在压缩包内双击，也不要把 `ChemLabStudio.exe` 单独拖出文件夹，需保留同级 `_internal` 依赖目录）。
4. 双击文件夹内的 **`ChemLabStudio.exe`** 即可直接启动（无 CMD 黑框，默认纯离线运行）。
## 核心特性

1. **模块化插件架构 (`core/plugin_base.py`)**
   - 统一 `ResearchPlugin` 接口与 `PluginRegistry` 注册机制，后续新增 XRD/FTIR/电化学等科研工具只需新增插件目录并注册即可自动接入侧边栏与全局服务。
2. **全局联网功能主动开关 (`core/settings.py`)**
   - 窗口右上角提供一键式 **联网开关**（默认关闭，严格纯离线运行）。
   - 关闭时 `NetworkController` 在底层拦截一切外部请求；开启后支持 PubChem 在线化学式补全并自动写入本地缓存，下次离线也可直接命中。
3. **物质质量与当量换算插件 (`plugins/stoichiometry/`)**
   - **彻底解决名称无法自动填充化学式的问题**：内置 110+ 高频科研/MOF/有机无机试剂中英文与缩写离线词库（`core/chemical_catalog.json`），支持实时模糊联想下拉、回车/失焦自动填充化学式、分子量与常见液体密度。
   - 支持固体称量、液体按密度量取、已知浓度溶液、纯度修正、多单位自由切换及 1 eq 基准联动，一键复制 TSV 表格粘贴至 Excel。
4. **BET 比表面积与 Rouquerol 分析插件 (`plugins/bet_analysis/`)**
   - 完全原创重写的纯 NumPy Rouquerol-Osterrieth 5 项一致性判据筛选引擎（C1–C5 均可独立开关与调参），同时支持手动指定 `p/p0` 区间拟合。
   - 支持 CSV / TXT / TSV / 原生 XLSX 多格式导入，自动识别并截取吸附分支。
   - 四联交互式 Matplotlib 看板（吸附等温线、Rouquerol 曲线、BET 线性拟合、可点击切换的合格候选区分布图），支持导出 300 DPI PNG/PDF 与 JSON/TXT 报告。
5. **MOF 缺陷数计算插件 (`plugins/mof_defects/`)**
   - **TGA 平台法**：内置 UiO-66、UiO-66-NH2、UiO-66-(OH)2、UiO-67、UiO-68、MOF-808、NU-1000 模板，并支持自定义任意金属簇/配体/残渣化学式实时计算分子量。
   - **1H NMR 峰面积比法 & TGA-NMR 联用**：计算调节剂/配体摩尔比、纯 NMR 推算缺失配体数，支持一键同步 TGA 结果拆分「调节剂封端缺陷」与「-OH/H₂O 封端缺陷」。
6. **消解核磁氢谱 (1H-NMR) 基团定量插件 (`plugins/nmr_groups/`)**
   - 参考 *Chem. Sci.* 2026 (CCEG-1, Fig. S6) 消解核磁分子式推演方法：输入任意数量特征峰的积分面积 $I_i$ 与等效质子数 $H_i$，选定基准基团及其分子式个数 $N_{\text{ref}}$，自动计算所有有机配体/调节剂/客体基团的准确个数 $N_i$。
   - 内置互补位点守恒与抗衡离子电荷守恒反推（如由 $\text{CH}_3\text{O}^-$ 反推 $\mu\text{-OH}^-$、由 $\text{OAc}^-$ 反推 $\text{Cl}^-$），并提供一键载入 CCEG-1 文献示例。

## 启动方式

- **无黑框独立 EXE 启动（推荐）**：直接双击项目根目录的 `ChemLabStudio.lnk` 快捷方式，或运行 `dist\ChemLabStudio\ChemLabStudio.exe`（完全无 CMD 黑窗）。
- **重新打包 EXE**：运行 `powershell -ExecutionPolicy Bypass -File build_exe.ps1`。
- **源码运行**：

```powershell
python main.py
```

## 运行单元测试

```powershell
python -m unittest discover -s tests -v
```
