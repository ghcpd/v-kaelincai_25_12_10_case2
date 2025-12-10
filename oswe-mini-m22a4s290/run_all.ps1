# PowerShell script to run tests and collect artifacts
$resultsDir = Join-Path -Path $PSScriptRoot -ChildPath 'results'
$logsDir = Join-Path -Path $PSScriptRoot -ChildPath 'logs'
if (!(Test-Path $resultsDir)) { New-Item -ItemType Directory -Path $resultsDir | Out-Null }
if (!(Test-Path $logsDir)) { New-Item -ItemType Directory -Path $logsDir | Out-Null }
$pytest = "pytest -q --maxfail=1" | Out-String
Write-Host "Running pytest..."
# run pytest and capture
& pytest -q --maxfail=1 2>&1 | Tee-Object -FilePath (Join-Path $logsDir 'log_post.txt')
$exitCode = $LASTEXITCODE
# generate results JSON
$result = @{ timestamp = (Get-Date).ToUniversalTime().ToString('o'); pytest_returncode = $exitCode }
$result | ConvertTo-Json | Out-File -FilePath (Join-Path $resultsDir 'results_post.json') -Encoding utf8
Write-Host "Wrote results to $resultsDir\results_post.json"
if ($exitCode -ne 0) { exit $exitCode }