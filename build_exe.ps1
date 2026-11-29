$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

$appVersion = python -c "from core.version import APP_VERSION; print(APP_VERSION)"
$verTuple = python -c "from core.version import VERSION_TUPLE; print(','.join(str(x) for x in VERSION_TUPLE))"

Write-Host "Building ChemLabStudio v$appVersion (windowless, no CMD console)..." -ForegroundColor Cyan

# Generate PyInstaller Windows PE VersionInfo file so EXE right-click -> Properties shows exact version
$versionFile = Join-Path $PSScriptRoot "build_version_info.txt"
@"
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=($verTuple),
    prodvers=($verTuple),
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        '040904B0',
        [
          StringStruct('CompanyName', 'ChemLab Studio Open Research'),
          StringStruct('FileDescription', 'ChemLab Studio — 多功能科研集成插件工作台'),
          StringStruct('FileVersion', '$appVersion'),
          StringStruct('InternalName', 'ChemLabStudio'),
          StringStruct('OriginalFilename', 'ChemLabStudio.exe'),
          StringStruct('ProductName', 'ChemLab Studio'),
          StringStruct('ProductVersion', '$appVersion')
        ]
      )
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"@ | Set-Content -Path $versionFile -Encoding UTF8

$iconPath = Join-Path $PSScriptRoot "assets\app_icon.ico"

try {
    python -m PyInstaller `
        --noconfirm `
        --clean `
        --windowed `
        --onedir `
        --name "ChemLabStudio" `
        --icon "$iconPath" `
        --version-file "$versionFile" `
        --add-data "core/chemical_catalog.json;core" `
        --add-data "assets/app_icon.ico;assets" `
        --hidden-import xlrd `
        --exclude-module tkinter `
        main.py
} finally {
    Remove-Item $versionFile -Force -ErrorAction SilentlyContinue
}

$exePath = Join-Path $PSScriptRoot "dist\ChemLabStudio\ChemLabStudio.exe"
if (-not (Test-Path $exePath)) {
    throw "Build failed: $exePath not found."
}

# Create a clean root-level Windows shortcut (.lnk) pointing to the windowless EXE
$lnkPath = Join-Path $PSScriptRoot "ChemLabStudio.lnk"
$wsh = New-Object -ComObject WScript.Shell
$shortcut = $wsh.CreateShortcut($lnkPath)
$shortcut.TargetPath = $exePath
$shortcut.WorkingDirectory = Split-Path $exePath -Parent
$shortcut.IconLocation = "$exePath,0"
$shortcut.Description = "ChemLab Studio v$appVersion — 多功能科研集成插件工作台（无控制台窗口）"
$shortcut.Save()

Write-Host "Build succeeded! Version: v$appVersion" -ForegroundColor Green
Write-Host "EXE: $exePath"
Write-Host "Shortcut: $lnkPath"
