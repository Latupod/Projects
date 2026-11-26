# Builds nearby_cabs.exe with the Visual Studio 2022 C++ tools already on this machine.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
if (-not (Test-Path $vswhere)) {
    throw "Visual Studio Build Tools were not found."
}

$vs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $vs) {
    throw "The C++ build tools workload is not installed."
}

$vcvars = Join-Path $vs "VC\Auxiliary\Build\vcvars64.bat"
New-Item -ItemType Directory -Force -Path (Join-Path $root "bin") | Out-Null

$compile = "cl /nologo /std:c++17 /EHsc /W4 /O2 /Fo:bin\ /Fe:bin\nearby_cabs.exe src\main.cpp"
cmd /c "`"$vcvars`" >nul && $compile"
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

Write-Host "Built bin\nearby_cabs.exe"
