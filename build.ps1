[CmdletBinding()]
param(
    [string]$IsccPath,
    [switch]$PortableOnly
)
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python)) { throw 'Create .venv and install requirements-build.txt first. See README.md.' }
    function Run-Python {
        & $python @args
        if ($LASTEXITCODE -ne 0) { throw "Python command failed with exit code $LASTEXITCODE." }
    }
    Run-Python -m unittest discover -s tests -v
    if (-not (Test-Path -LiteralPath 'assets\app.ico')) { Run-Python tools\generate_icon.py }
    Run-Python tools\collect_notices.py
    Run-Python -m PyInstaller --noconfirm --clean --onedir --windowed --name FormatConvert --icon assets/app.ico --add-data 'assets/app.ico:assets' --add-data 'build/notices:notices' --add-data 'assets/u2netp.onnx:assets' --collect-binaries onnxruntime --collect-binaries rawpy --collect-all imageio_ffmpeg --collect-all pypdfium2_raw --collect-data docx app.py
    New-Item -ItemType Directory -Path release -Force | Out-Null
    Run-Python -m zipfile -c release/FormatConvert-Portable.zip dist/FormatConvert
    if ($PortableOnly) { Write-Host 'Portable application is in dist\FormatConvert.'; return }
    if (-not $IsccPath) {
        $command = Get-Command ISCC.exe -ErrorAction SilentlyContinue
        $candidates = @(
            $command.Source
            "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
            "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
            "$env:ProgramFiles\Inno Setup 7\ISCC.exe"
        )
        $IsccPath = $candidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
    }
    if (-not $IsccPath) { throw 'Install Inno Setup or pass -IsccPath with the full path to ISCC.exe.' }
    & $IsccPath installer.iss
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed with exit code $LASTEXITCODE." }
    Get-FileHash .\release\Setup.exe -Algorithm SHA256
}
finally {
    Pop-Location
}

