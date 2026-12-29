# Builds dist\Roonevis-Setup.exe. Only on Windows, with uv and Inno Setup 6.7. GitHub does it: .github/workflows/installer.yml
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $true
Set-Location "$PSScriptRoot\.."
uv sync --python 3.12 --no-dev --group installer
uv run --no-sync python installer/facts.py
uv run --no-sync pyinstaller --noconfirm --clean --workpath build installer/roonevis.spec
& "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" /Qp installer\setup.iss
Get-Item dist\Roonevis-Setup.exe | Format-Table Name, Length
