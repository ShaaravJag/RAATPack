# Makes dist\RAATPack4-Setup.exe, the one file to pass on. It installs a program that opens with a double click and needs no Python.
#
#   powershell -ExecutionPolicy Bypass -File build\build_windows.ps1
#
# It needs Python 3.12 (64-bit), Node and Inno Setup 6. GitHub runs it too, so nobody needs a Windows computer: .github/workflows/release-v4.yml
# Set PYTHON to use a certain Python 3.12.
$ErrorActionPreference = "Stop"
$env:PYTHONIOENCODING = "utf-8"          # the checks print characters that a Windows console does not know by itself

$Here = $PSScriptRoot
$Backend = Join-Path $Here "..\backend"
$Frontend = Join-Path $Here "..\frontend"
$Program = Join-Path $Here "dist\RAATPack4"
$Py = Join-Path $Here ".venv\Scripts\python.exe"
$Fits = "import sys, sysconfig; sys.exit(sys.version_info[:2] != (3, 12) or sysconfig.get_platform() != 'win-amd64')"

# PowerShell goes on after a program that failed, so each one is followed by this.
function Stop-IfFailed($What) { if ($LASTEXITCODE -ne 0) { throw "STOPPED: $What" } }

Write-Host "`n1. Finding Python and Inno Setup"
$Inno = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Inno) { throw "STOPPED: This needs Inno Setup 6 from jrsoftware.org, which makes the installer." }
$Found = if ($env:PYTHON) { $env:PYTHON } else { "python" }
& $Found -c $Fits
Stop-IfFailed "This needs the 64-bit Python 3.12 from python.org. If it is not the first one that is found, set PYTHON to it."
& $Found --version

Write-Host "`n2. Installing the exact library versions"
if (-not (Test-Path $Py)) { & $Found -m venv (Join-Path $Here ".venv"); Stop-IfFailed "No place for the libraries could be made." }
& $Py -m pip install --quiet --disable-pip-version-check -r (Join-Path $Backend "requirements.lock") -r (Join-Path $Here "requirements-build.txt")
Stop-IfFailed "The libraries could not be installed."

Write-Host "`n3. Comparing the calculations with version 3, with this Python and these libraries"
Push-Location $Backend
$Compared = & $Py -B -m scripts.verify_engine
$Same = $LASTEXITCODE -eq 0
Pop-Location
if ($Same) { $Compared | Select-Object -Last 3 } else { $Compared; throw "STOPPED: The calculations differ from version 3." }

Write-Host "`n4. Making the screens"
# npm.cmd, because PowerShell would keep the -- for itself. Not in frontend\dist, because a version 4 that is running from the project shows what is in there.
Push-Location $Frontend
if (-not (Test-Path "node_modules")) { & npm.cmd ci; Stop-IfFailed "The parts for the screens could not be installed." }
& npm.cmd run build --silent -- --outDir (Join-Path $Here "build\screens") --emptyOutDir --logLevel warn
Stop-IfFailed "The screens could not be made."
Pop-Location

Write-Host "`n5. Making the program"
if (Test-Path $Program) { Remove-Item $Program -Recurse -Force }
Push-Location $Here
& $Py -m PyInstaller --noconfirm --clean --log-level WARN raatpack4.spec
Stop-IfFailed "The program could not be made."
Pop-Location

Write-Host "`n6. Checking the program"
& $Py -B -W ignore (Join-Path $Here "check_app.py") (Join-Path $Program "RAATPack4.exe")
Stop-IfFailed "The program does not do what it should."

Write-Host "`n7. Making the installer"
$Version = & $Py -B -c "import sys; sys.path.insert(0, sys.argv[1]); import raatpack4; print(raatpack4.__version__)" $Backend
Stop-IfFailed "The version is not known."
$Number = [regex]::Match($Version, "^\d+\.\d+\.\d+").Value          # 4.0.0 for the beta 4.0.0b1
$Setup = Join-Path $Here "dist\RAATPack4-Setup.exe"
if (Test-Path $Setup) { Remove-Item $Setup }
& $Inno /Q "/DVersion=$Version" "/DNumber=$Number" (Join-Path $Here "windows\setup.iss")
Stop-IfFailed "The installer could not be made."
Write-Host ("`nDone: {0} ({1:N0} MB), version {2}" -f $Setup, ((Get-Item $Setup).Length / 1MB), $Version)
Write-Host "It is not signed by a registered publisher. Windows may ask for More info > Run anyway."
