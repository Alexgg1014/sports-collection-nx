# Gets a private copy of Python (12 MB, checked against its SHA-256) and starts the installer with it.
# Nothing is installed in Windows: everything stays in this folder.
$ErrorActionPreference = 'Stop'
$top = Split-Path $PSScriptRoot
$python = Join-Path $top 'build\boot\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
  $url = 'https://www.python.org/ftp/python/3.14.4/python-3.14.4-embed-amd64.zip'
  $sha = 'cda80a9b1e75c0f1b4f9872ca1b417f0d19bce32facc811aea9180e70fad5fb9'
  $dl = Join-Path $top 'work\dl'
  New-Item -ItemType Directory -Force $dl | Out-Null
  $zip = Join-Path $dl 'python-embed.zip'
  if (-not (Test-Path -LiteralPath $zip) -or (Get-FileHash -LiteralPath $zip).Hash -ne $sha) {
    Write-Host 'Downloading Python (12 MB)...'
    [Net.ServicePointManager]::SecurityProtocol = 'Tls12'
    $ProgressPreference = 'SilentlyContinue'
    Invoke-WebRequest -UseBasicParsing $url -OutFile $zip
    if ((Get-FileHash -LiteralPath $zip).Hash -ne $sha) { throw 'The Python download does not match its checksum. Try again.' }
  }
  $new = Join-Path $top 'build\boot.part'
  if (Test-Path -LiteralPath $new) { Remove-Item -LiteralPath $new -Recurse -Force }
  New-Item -ItemType Directory -Force $new | Out-Null
  Expand-Archive -LiteralPath $zip -DestinationPath $new
  Move-Item -LiteralPath $new -Destination (Join-Path $top 'build\boot')
}
$env:PYTHONUTF8 = '1'
& $python -u (Join-Path $PSScriptRoot 'server.py')
