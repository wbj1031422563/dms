[CmdletBinding()]
param(
    [switch]$Json,
    [switch]$StrictTargets
)

$ErrorActionPreference = "Stop"
$scriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$repoRoot = Split-Path -Parent $scriptRoot
$backendRoot = Join-Path $repoRoot "backend"
$pythonCommand = $env:DMS_PYTHON
if (-not $pythonCommand) { $pythonCommand = "python" }
$steps = [System.Collections.Generic.List[object]]::new()
$failed = $false
$environmentIssue = $false

function Invoke-VerificationStep {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][string[]]$Arguments,
        [switch]$EnvironmentAllowed
    )

    $startedAt = Get-Date
    Push-Location $backendRoot
    $previousErrorAction = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $output = @(& $pythonCommand @Arguments 2>&1 | Out-String)
        $exitCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousErrorAction
        Pop-Location
    }
    $stepStatus = "passed"
    if ($exitCode -ne 0) {
        $stepStatus = "failed"
        if ($EnvironmentAllowed) { $stepStatus = "environment" }
    }
    $stepOutput = (($output -join "") -split "`r?`n" | Where-Object { $_.Trim() } | Select-Object -Last 5) -join " | "
    $steps.Add([pscustomobject]@{
        name = $Name
        status = $stepStatus
        exit_code = $exitCode
        elapsed_ms = [int](((Get-Date) - $startedAt).TotalMilliseconds)
        output_tail = $stepOutput
    })
    if ($exitCode -ne 0) {
        if ($EnvironmentAllowed) { $script:environmentIssue = $true }
        else { $script:failed = $true }
    }
    return $output -join ""
}

Invoke-VerificationStep -Name "django_check" -Arguments @("manage.py", "check") | Out-Null
Invoke-VerificationStep -Name "internal_sso_tests" -Arguments @("manage.py", "test", "internal_sso", "--keepdb", "--verbosity", "1") | Out-Null
$runtimeArguments = @("manage.py", "check_local_runtime", "--json")
if ($StrictTargets) {
    $runtimeArguments += "--strict"
    $runtimeArguments += "--require-internal-sso"
}
$runtimeText = Invoke-VerificationStep -Name "local_runtime" -Arguments $runtimeArguments -EnvironmentAllowed
try {
    $runtime = $runtimeText | ConvertFrom-Json
    if ($runtime.status -eq "warning" -or $runtime.status -eq "error") {
        $environmentIssue = $true
    }
} catch {
    $environmentIssue = $true
}

$contractText = Invoke-VerificationStep -Name "contract_export" -Arguments @("manage.py", "export_internal_sso_contract")
try {
    $contract = $contractText | ConvertFrom-Json
    $contractValid = ($contract.contract_version -eq "internal-sso-v1") -and ($contract.lifetime.single_use -eq $true) -and ($contract.signature.message -eq "target|ticket|ts")
    if (-not $contractValid) { $script:failed = $true }
    $contractStatus = "failed"
    $contractExitCode = 1
    $contractOutput = "contract fields are invalid"
    if ($contractValid) {
        $contractStatus = "passed"
        $contractExitCode = 0
        $contractOutput = "internal-sso-v1 / single_use / target|ticket|ts"
    }
    $steps.Add([pscustomobject]@{
        name = "contract_assertions"
        status = $contractStatus
        exit_code = $contractExitCode
        elapsed_ms = 0
        output_tail = $contractOutput
    })
} catch {
    $script:failed = $true
    $steps.Add([pscustomobject]@{
        name = "contract_assertions"
        status = "failed"
        exit_code = 1
        elapsed_ms = 0
        output_tail = "contract JSON parse failed"
    })
}

$targetArguments = @("manage.py", "check_internal_sso_targets")
if ($StrictTargets) { $targetArguments += "--strict" }
Invoke-VerificationStep -Name "target_registry" -Arguments $targetArguments | Out-Null

$reportStatus = "passed"
if ($environmentIssue) { $reportStatus = "environment" }
if ($failed) { $reportStatus = "failed" }
$reportExitCode = 0
if ($environmentIssue) { $reportExitCode = 2 }
if ($failed) { $reportExitCode = 1 }
$report = [pscustomobject]@{
    status = $reportStatus
    exit_code = $reportExitCode
    strict_targets = [bool]$StrictTargets
    external_network_probe = $false
    steps = @($steps)
}

if ($Json) {
    $report | ConvertTo-Json -Depth 6
} else {
    Write-Host "Internal SSO verification: $($report.status)"
    $steps | Format-Table name, status, exit_code, elapsed_ms -AutoSize
    if (-not $StrictTargets) {
        Write-Host "Note: unregistered targets are warnings by default; use -StrictTargets before release."
    }
}

if ($failed) { exit 1 }
if ($environmentIssue) { exit 2 }
