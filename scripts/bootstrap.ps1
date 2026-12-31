# Run from any directory: & 'path\to\gesture-fighter\scripts\bootstrap.ps1'
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw 'uv is unavailable. Use the Python/pip installation instructions in README.md.'
}
$previousCache = $env:UV_CACHE_DIR
$previousPythonDirectory = $env:UV_PYTHON_INSTALL_DIR
Push-Location -LiteralPath $projectRoot
try {
    $env:UV_CACHE_DIR = Join-Path $projectRoot '.cache\uv'
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $projectRoot '.python'
    & uv sync --locked --all-extras
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
    if (-not (Test-Path -LiteralPath '.env')) {
        Copy-Item -LiteralPath '.env.example' -Destination '.env'
    }
    & '.\.venv\Scripts\python.exe' -m scripts.download_hand_model
    if ($LASTEXITCODE -ne 0) { throw 'Hand model installation failed.' }
    & '.\.venv\Scripts\python.exe' -m scripts.check_setup
    if ($LASTEXITCODE -ne 0) { throw 'Setup verification failed.' }
    & '.\.venv\Scripts\python.exe' -m scripts.check_vision
    if ($LASTEXITCODE -ne 0) { throw 'Hand tracking verification failed.' }
    Write-Output 'Setup complete. Start the client: .\.venv\Scripts\python.exe -m client.main'
} finally {
    $env:UV_CACHE_DIR = $previousCache
    $env:UV_PYTHON_INSTALL_DIR = $previousPythonDirectory
    Pop-Location
}
