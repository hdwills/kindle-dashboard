param(
    [switch]$InstallDependencies
)

$ErrorActionPreference = 'Stop'
$previewPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $previewPython)) {
    throw 'Create the virtual environment first: py -3 -m venv .venv'
}

Push-Location $PSScriptRoot
try {
    if ($InstallDependencies) {
        & $previewPython -m pip install -r dashboard\requirements.txt
        if ($LASTEXITCODE -ne 0) {
            throw 'Dependency installation failed.'
        }
    }

    & $previewPython dashboard\render_dashboard.py
    if ($LASTEXITCODE -ne 0) {
        throw 'Dashboard generation failed.'
    }
} finally {
    Pop-Location
}
