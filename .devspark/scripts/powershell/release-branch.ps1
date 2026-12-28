#!/usr/bin/env pwsh
#requires -Version 7.0
param(
    [Parameter(Position = 0, ValueFromRemainingArguments)]
    [string[]]$Arguments,
    [switch]$Json,
    [switch]$Yes,
    [switch]$DryRun
)
$engine = Join-Path (Split-Path $PSScriptRoot -Parent) 'release-branch.py'
$engineArgs = @('--shell', 'pwsh')
if ($Json) { $engineArgs += '--json' }
if ($Yes) { $engineArgs += '--yes' }
if ($DryRun) { $engineArgs += '--dry-run' }
$engineArgs += $Arguments
& python $engine @engineArgs
exit $LASTEXITCODE
