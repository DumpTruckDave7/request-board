# Paragon weekly backup (runs on the basement computer, Sundays 11 PM, from Task Scheduler)
# Copies the synced SharePoint library to the E: drive and keeps every version:
#   Current\            full copy; files deleted from SharePoint are never removed here
#   Weekly\yyyy-MM-dd\  everything changed in the last 8 days, one folder per week
#   Hub code\           a zip of the hub's code each week
# Writes Claude Tools\Backup\backup_status.json into the synced library so the board shows "Files Backup".
# Each top-level folder is freed back to "online only" right after it is copied, so the C: drive doesn't fill up.

$ErrorActionPreference = "Continue"
$Drive  = "E:\"
$Dest   = Join-Path $Drive "Paragon Property Management - Sharepoint Backup"
$Stamp  = Get-Date -Format "yyyy-MM-dd"
$Log    = Join-Path $Dest "backup log.txt"
$started = Get-Date

function Say($m) { $line = (Get-Date -Format "yyyy-MM-dd HH:mm:ss") + "  " + $m; Write-Host $line; try { Add-Content -Path $Log -Value $line } catch {} }

# Find the synced Paragon library (OneDrive puts it under the user folder, e.g. "Paragon Management LLC")
$root = Get-ChildItem $env:USERPROFILE -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^Paragon' } | Select-Object -First 1
# Also back up OneDrive folders (e.g. "OneDrive - Paragon Management LLC") into their own folder on the drive
$oneDrives = @(Get-ChildItem $env:USERPROFILE -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^OneDrive' })
$ok = $true; $note = ""; $files = 0; $copiedMB = 0

if (-not (Test-Path $Drive)) { $ok = $false; $note = "Backup drive E: is not plugged in" }
elseif (-not $root) { $ok = $false; $note = "SharePoint library is not synced on this computer" }

if ($ok) {
  New-Item -ItemType Directory -Force -Path $Dest, (Join-Path $Dest "Current"), (Join-Path $Dest "Weekly\$Stamp"), (Join-Path $Dest "Hub code") | Out-Null
  Say "Backup started from $($root.FullName)"
  # Work one folder at a time so only one folder is downloaded on C: at once.
  # Units: SharePoint library\folder, and each OneDrive\folder. Same folder structure as SharePoint/OneDrive.
  $units = @()
  foreach ($lib in Get-ChildItem $root.FullName -Directory -ErrorAction SilentlyContinue) {
    foreach ($top in Get-ChildItem $lib.FullName -Force -ErrorAction SilentlyContinue) { $units += ,@($top, (Join-Path $lib.Name $top.Name), $lib.FullName, $lib.Name) }
  }
  foreach ($od in $oneDrives) {
    foreach ($top in Get-ChildItem $od.FullName -Force -ErrorAction SilentlyContinue) { $units += ,@($top, (Join-Path $od.Name $top.Name), $od.FullName, $od.Name) }
  }
  foreach ($u in $units) {
    $top = $u[0]; $rel = $u[1]; $parent = $u[2]; $parentRel = $u[3]
    $cur = Join-Path $Dest "Current\$rel"
    $wk  = Join-Path $Dest "Weekly\$Stamp\$rel"
    if ($top.PSIsContainer) {
      robocopy $top.FullName $wk /E /MAXAGE:8 /R:2 /W:5 /NP /NFL /NDL /XJ /XD ".*" | Out-Null
      robocopy $top.FullName $cur /E /XO /R:2 /W:5 /NP /NFL /NDL /XJ /XD ".*" | Out-Null
      $rc = $LASTEXITCODE
      attrib +U -P "$($top.FullName)\*" /S /D 2>$null | Out-Null
    } else {
      robocopy $parent (Join-Path $Dest "Current\$parentRel") $top.Name /XO /R:2 /W:5 /NP /NFL /NDL | Out-Null
      $rc = $LASTEXITCODE
    }
    if ($rc -ge 8) { $ok = $false; $note = "Some files in '$rel' could not be copied (robocopy code $rc)"; Say $note } else { Say "Copied $rel" }
  }
  # Remove an empty weekly folder (nothing changed that week)
  $wkRoot = Join-Path $Dest "Weekly\$Stamp"
  if (-not (Get-ChildItem $wkRoot -Recurse -File -ErrorAction SilentlyContinue | Select-Object -First 1)) { Remove-Item $wkRoot -Recurse -Force -ErrorAction SilentlyContinue }
  # Hub code
  try {
    Invoke-WebRequest -UseBasicParsing "https://github.com/DumpTruckDave7/request-board/archive/refs/heads/main.zip" -OutFile (Join-Path $Dest "Hub code\request-board $Stamp.zip")
    Say "Saved hub code"
  } catch { Say "Hub code download failed: $($_.Exception.Message)" }
  $all = Get-ChildItem (Join-Path $Dest "Current") -Recurse -File -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum
  $files = $all.Count; $copiedMB = [math]::Round(($all.Sum / 1MB), 0)
  if ($ok) { $note = "$files files backed up to the E: drive" }
}

$free = try { [math]::Round((Get-PSDrive E).Free / 1GB, 0) } catch { $null }
$status = [ordered]@{ at = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ"); ok = $ok; note = $note; files = $files; sizeMB = $copiedMB; driveFreeGB = $free; minutes = [math]::Round(((Get-Date) - $started).TotalMinutes, 0); computer = $env:COMPUTERNAME }
Say ("Finished: " + ($status | ConvertTo-Json -Compress))

# Status file for the board, saved into the synced library (Claude Tools\Backup)
if ($root) {
  $tools = Get-ChildItem $root.FullName -Directory -Recurse -Depth 2 -Filter "Claude Tools" -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($tools) {
    $bk = Join-Path $tools.FullName "Backup"
    New-Item -ItemType Directory -Force -Path $bk | Out-Null
    $status | ConvertTo-Json | Set-Content -Path (Join-Path $bk "backup_status.json") -Encoding UTF8
  }
}
