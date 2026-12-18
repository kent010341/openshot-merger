# 把本資料夾加進 PATH 後可直接執行 openshot-merger ...
$root = Split-Path -Parent $PSScriptRoot
$py = Get-Command python -ErrorAction SilentlyContinue
if ($py) { & python (Join-Path $root 'merger.py') @args }
elseif (Get-Command py -ErrorAction SilentlyContinue) { & py -3 (Join-Path $root 'merger.py') @args }
else { Write-Error '找不到 python'; exit 127 }
exit $LASTEXITCODE
