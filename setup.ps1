[CmdletBinding()]
param(
    [ValidateRange(1,65535)][int]$Port = 8765,
    [string]$Model = '',
    [switch]$DemoOnly
)

$ErrorActionPreference = 'Stop'
if ($DemoOnly -and $Model) { throw 'Choose either -DemoOnly or -Model.' }

$python = $null
$prefix = @()
foreach ($name in @('py', 'python')) {
    $candidate = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue
    if (-not $candidate) { continue }
    $candidate = @($candidate)[0]
    # Ignore the Microsoft Store alias. It may open a store window on first use.
    if ($candidate.Source -like '*\Microsoft\WindowsApps\python.exe') { continue }
    $argv = @()
    if ($name -eq 'py') { $argv = @('-3') }
    & ($candidate.Source) @argv -I -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>$null
    if ($LASTEXITCODE -eq 0) {
        $python = $candidate.Source
        $prefix = $argv
        break
    }
}
if (-not $python) {
    throw 'Python 3.10+ is required. Install it from https://www.python.org/downloads/windows/ and reopen PowerShell.'
}

$entry = Join-Path $PSScriptRoot 'starter.py'
$run = @('-I', '-B', $entry, '--port', "$Port")
if ($DemoOnly) { $run += '--demo-only' }
if ($Model) { $run += @('--model', $Model) }
& $python @prefix @run
exit $LASTEXITCODE
