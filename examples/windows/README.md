# HTTP-Release-Gate on Windows PowerShell

This guide explains how to run HTTP-Release-Gate on Windows.
## Prerequisites

- Windows PowerShell 5.1 or later.
- Python 3.10 or later.
- Python Launcher (`py`) available in PowerShell.

Check your versions:

Version information collected: Windows PowerShell 5.1 (Build 26100) and Python 3.10.7.

## Download the standalone application

Download [release-check.pyz](https://github.com/ppsudipta/HTTP-Release-Gate/releases/download/v1.2.0/release-check.pyz) and save it in a temporary working directory.

In PowerShell:

    $workDir = Join-Path $env:TEMP "http-release-gate-demo"
    New-Item -ItemType Directory -Force -Path $workDir | Out-Null
    Set-Location $workDir

Move the downloaded `release-check.pyz` into this directory.

## Run a passing check

    py -3 .\release-check.pyz --demo healthy --format text
    $healthyExitCode = $LASTEXITCODE
    Write-Host "Exit code: $healthyExitCode"

Expected exit code: `0` (passed).

## Run a blocked check and generate an HTML report

The login demo simulates a login page returning HTML when the API is expected to return JSON.

    py -3 .\release-check.pyz --demo login --format text --html .\login-blocked.html
    $blockedExitCode = $LASTEXITCODE
    Write-Host "Exit code: $blockedExitCode"

Expected exit code: `1` (blocked). This is expected for this demo.

## Open the HTML report

    Invoke-Item .\login-blocked.html

The generated HTML report can be opened locally in a browser without a running application or internet connection.

Use a new filename for each report to avoid overwriting an earlier report. Keep generated reports in a temporary working directory rather than the project source directory.

## Understanding exit codes

| Exit code | Meaning |
| --- | --- |
| `0` | Release check passed |
| `1` | Release check blocked |

In PowerShell, `$LASTEXITCODE` contains the exit code from the most recently executed native command. Capture it immediately after running HTTP-Release-Gate, before running another command.
