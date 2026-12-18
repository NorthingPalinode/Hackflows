# Render scratch VITS lines in .local only. For NextRouter studio recordings see tools/cast.py.
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$env:PYTHONUTF8 = '1'
& .\.venv\Scripts\python.exe tools\voices.py @args
if ($LASTEXITCODE -ne 0) { throw 'Local speech rendering failed.' }
