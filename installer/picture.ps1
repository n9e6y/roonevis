# A picture of the whole screen, for looking at what a person would see.
param([string]$To)
try { Set-DisplayResolution -Width 1366 -Height 768 -Force -ErrorAction Stop; Start-Sleep 2 } catch { Write-Output "Screen size not changed: $_" }
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$screen = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$picture = New-Object System.Drawing.Bitmap $screen.Width, $screen.Height
[System.Drawing.Graphics]::FromImage($picture).CopyFromScreen($screen.Location, [System.Drawing.Point]::Empty, $screen.Size)
$picture.Save("$PWD\$To")
