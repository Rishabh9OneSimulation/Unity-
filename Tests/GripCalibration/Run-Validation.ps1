param(
    [string]$UnityEditor = 'C:\Program Files\Unity\Hub\Editor\6000.5.10f1\Editor\Unity.exe'
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$validationRoot = Join-Path $projectRoot 'Temp/GripPersistenceValidation'
if (-not (Test-Path -LiteralPath $UnityEditor)) { throw "Unity editor not found: $UnityEditor" }
foreach ($folder in @('Assets/Runtime', 'Assets/Editor', 'Packages', 'ProjectSettings')) {
    New-Item -ItemType Directory -Force -Path (Join-Path $validationRoot $folder) | Out-Null
}

$runtimeFiles = @(
    'Assets/Scripts/Instruments/GripRotationCalibration.cs',
    'Assets/Scripts/Instruments/ProbeController.cs',
    'Assets/Scripts/Instruments/NeedleController.cs',
    'Assets/Scripts/Hands/HandAnchor.cs',
    'Assets/Scripts/Hands/LeftHandController.cs',
    'Assets/Scripts/Hands/RightHandController.cs',
    'Assets/Scripts/Tracking/TrackingManager.cs',
    'Assets/Scripts/Tracking/CoordinateMapper.cs',
    'Assets/Scripts/Tracking/PoseData.cs',
    'Assets/Scripts/Tracking/UDPReceiver.cs'
    'Assets/Scripts/UI/WorkspaceRangeHUD.cs'
)
foreach ($relativePath in $runtimeFiles) {
    Copy-Item -LiteralPath (Join-Path $projectRoot $relativePath) -Destination (Join-Path $validationRoot 'Assets/Runtime') -Force
}
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'GripCalibrationChecks.cs') -Destination (Join-Path $validationRoot 'Assets/Editor') -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'minimal-packages.json') -Destination (Join-Path $validationRoot 'Packages/manifest.json') -Force
Copy-Item -LiteralPath (Join-Path $projectRoot 'ProjectSettings/ProjectVersion.txt') -Destination (Join-Path $validationRoot 'ProjectSettings') -Force

$validationLog = Join-Path $validationRoot 'validation.log'
$arguments = @('-batchmode', '-nographics', '-quit', '-projectPath', ('"{0}"' -f $validationRoot),
    '-executeMethod', 'GripCalibrationChecks.Run', '-logFile', ('"{0}"' -f $validationLog))
Write-Output "Running isolated Unity grip checks. Log: $validationLog"
$validationProcess = Start-Process -FilePath $UnityEditor -ArgumentList $arguments -WindowStyle Hidden -PassThru
Write-Output "Validation Unity process: $($validationProcess.Id)"
# Unity may leave service helpers running; wait for this editor, not its process tree.
$validationProcess.WaitForExit()
$validationProcess.Refresh()
if (Test-Path -LiteralPath $validationLog) {
    Get-Content -LiteralPath $validationLog | Select-String -Pattern 'GRIP_PERSISTENCE_|PASS |error CS|error:|Error:|[Ll]icensing.*[Ee]rror'
}
if ($validationProcess.ExitCode -ne 0) { throw "Unity validation exited with code $($validationProcess.ExitCode). See $validationLog" }
if (-not (Select-String -LiteralPath $validationLog -Pattern 'GRIP_PERSISTENCE_PASSED' -Quiet)) {
    throw "Unity exited without completing grip validation. See $validationLog"
}
