# Open the CV .docx in Word, add live links, and save it as PDF. Called by build_web_cv.py.
# Keep this file ASCII: Windows PowerShell 5.1 reads it with the system code page.
param(
  [Parameter(Mandatory = $true)][string]$Docx,
  [Parameter(Mandatory = $true)][string]$Pdf,
  [Parameter(Mandatory = $true)][string]$LinkFile
)
$ErrorActionPreference = 'Stop'

# one "text<TAB>address" per line, already ordered longest first
$pairs = @(Get-Content -LiteralPath $LinkFile -Encoding UTF8 | Where-Object { $_ } |
    ForEach-Object { , ($_ -split "`t") })

$word = New-Object -ComObject Word.Application
try {
  $word.Visible = $false
  $word.DisplayAlerts = 0
  $doc = $word.Documents.Open($Docx, $false, $false, $false)
  $n = 0
  foreach ($pair in $pairs) {
    $start = 0
    # the guard and Wrap = 0 stop Find from looping back to the top forever
    for ($guard = 0; $guard -lt 60; $guard++) {
      $r = $doc.Range($start, $doc.Content.End)
      if (-not $r.Find.Execute($pair[0], $false, $false, $false, $false, $false, $true, 0)) { break }
      if ($r.Start -lt $start) { break }
      $prev = ''
      if ($r.Start -gt 0) { $prev = $doc.Range($r.Start - 1, $r.Start).Text }
      if ($r.Hyperlinks.Count -eq 0 -and $prev -ne '.' -and $prev -ne '@') {
        $h = $doc.Hyperlinks.Add($r, $pair[1])
        $start = $h.Range.End
        $n++
      } else {
        $start = $r.End
      }
    }
  }
  $doc.ExportAsFixedFormat($Pdf, 17, $false, 0, 0, 1, 1, 0, $true, $true, 1, $true, $true, $false)
  Write-Output "links added: $n, pages: $($doc.ComputeStatistics(2))"
  $doc.Close($false)
} finally {
  $word.Quit()
  [void][Runtime.InteropServices.Marshal]::ReleaseComObject($word)
}
