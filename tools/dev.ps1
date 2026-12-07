# Prepara e roda o SDR Studio a partir do código-fonte (Windows 10/11, PowerShell).
#
#   .\tools\dev.ps1              # instala o que faltar, gera a interface e abre com o simulador
#   .\tools\dev.ps1 -Dongle      # usa o RTL-SDR (baixa o driver rtl-sdr-blog se faltar)
#   .\tools\dev.ps1 -Vite        # modo desenvolvimento da interface (recarrega ao salvar)
#   .\tools\dev.ps1 -Testes      # roda todos os testes
#
# Se o PowerShell recusar scripts, rode uma vez:
#   Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
param(
  [switch]$Dongle,
  [switch]$Vite,
  [switch]$Testes,
  [int]$Porta = 8740
)
$ErrorActionPreference = 'Stop'

$Raiz = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Raiz 'backend'
$Frontend = Join-Path $Raiz 'frontend'
$Py = Join-Path $Backend '.venv\Scripts\python.exe'

function Executar([string]$Pasta, [scriptblock]$Bloco) {
  Push-Location $Pasta
  try {
    & $Bloco
    if ($LASTEXITCODE -ne 0) { throw "Comando falhou (código $LASTEXITCODE)." }
  } finally { Pop-Location }
}

if (-not (Test-Path $Py)) {
  Write-Host '>> Criando ambiente Python em backend\.venv (precisa do Python 3.12)'
  if (Get-Command py -ErrorAction SilentlyContinue) { py -3.12 -m venv (Join-Path $Backend '.venv') }
  else { python -m venv (Join-Path $Backend '.venv') }
}
Write-Host '>> Instalando dependências do backend'
Executar $Backend { & $Py -m pip install -q -e '.[dev]' }

if (-not (Test-Path (Join-Path $Frontend 'node_modules'))) {
  Write-Host '>> Instalando dependências da interface (npm ci)'
  Executar $Frontend { npm ci }
}

if ($Testes) {
  Executar $Backend { & $Py -m pytest -q }
  Executar $Frontend { npm run check; npm test }
  $env:SDRSTUDIO_PYTHON = $Py
  Executar $Frontend { npm run e2e }
  exit 0
}

if ($Dongle -and -not (Test-Path (Join-Path $Backend 'driver\rtlsdr.dll'))) {
  Write-Host '>> Baixando o driver rtl-sdr-blog'
  Executar $Raiz { & $Py tools\baixar_driver.py }
}

if ($Vite) {
  $servidor = Start-Process -FilePath $Py -WorkingDirectory $Backend -PassThru -NoNewWindow `
    -ArgumentList @('-m', 'sdrstudio', '--simulador', '--sem-navegador', '--porta', $Porta)
  try {
    $env:SDRSTUDIO_BACKEND = "http://127.0.0.1:$Porta"
    Executar $Frontend { npx vite --open }
  } finally { Stop-Process -Id $servidor.Id -ErrorAction SilentlyContinue }
  exit 0
}

Executar $Frontend { npm run build }
$argumentos = @('-m', 'sdrstudio', '--porta', $Porta)
if (-not $Dongle) { $argumentos += '--simulador' }
Executar $Backend { & $Py @argumentos }
