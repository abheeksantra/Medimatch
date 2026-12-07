# Draws the synthetic prescription used by scripts/e2e-prescription.mjs:
# a clinic header, a diagonal "FOR OCR TESTING ONLY" watermark, three medicine
# lines and a disclaimer footer. Re-run only if the fixture needs to change.
param([string]$Out = (Join-Path $PSScriptRoot '..\backend\tests\fixtures\synthetic_prescription.png'))

Add-Type -AssemblyName System.Drawing
$w = 1240; $h = 1754   # A4 at 150 dpi
$bmp = New-Object System.Drawing.Bitmap $w, $h
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
$g.Clear([System.Drawing.Color]::White)

$ink = [System.Drawing.Brushes]::Black
$grey = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(90, 90, 90))
$fH = New-Object System.Drawing.Font 'Arial', 34, ([System.Drawing.FontStyle]::Bold)
$fS = New-Object System.Drawing.Font 'Arial', 20
$fRx = New-Object System.Drawing.Font 'Georgia', 40, ([System.Drawing.FontStyle]::Bold)
$fL = New-Object System.Drawing.Font 'Arial', 28

$g.DrawString('DEMO CLINIC - Sample Medicine List', $fH, $ink, 80, 60)
$g.DrawString('For OCR testing only', $fS, $grey, 80, 120)
$g.DrawLine((New-Object System.Drawing.Pen ([System.Drawing.Color]::Black), 3), 80, 170, $w - 80, 170)
$g.DrawString('Patient: Test Patient     Date: 07/12/2026', $fS, $ink, 80, 210)
$g.DrawString('Rx', $fRx, $ink, 80, 300)

$lines = @(
  '1. Dolo 650 - Paracetamol 650 mg tablet',
  '2. Telma 40 - Telmisartan 40 mg tablet',
  '3. Glycomet 500 - Metformin 500 mg tablet'
)
for ($i = 0; $i -lt $lines.Count; $i++) { $g.DrawString($lines[$i], $fL, $ink, 110, 420 + $i * 90) }

# Light diagonal watermark across the middle of the page
$wm = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(40, 200, 0, 0))
$g.TranslateTransform(300, 1250); $g.RotateTransform(-25)
$g.DrawString('FOR OCR TESTING ONLY', (New-Object System.Drawing.Font 'Arial', 60, ([System.Drawing.FontStyle]::Bold)), $wm, 0, 0)
$g.ResetTransform()

$g.DrawString('Not valid for treatment', $fS, $grey, 80, $h - 140)
$g.DrawString('This document is a synthetic medicine list for testing.   Page 1 of 1', $fS, $grey, 80, $h - 100)

$bmp.Save([System.IO.Path]::GetFullPath($Out), [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
Write-Output "Wrote $Out"
