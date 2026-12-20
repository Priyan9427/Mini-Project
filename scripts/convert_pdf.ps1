$docx = (Resolve-Path 'research_paper\final\OceanX_IEEE_improved.docx').Path
$pdf  = $docx -replace '\.docx$', '.pdf'
$wd   = New-Object -ComObject Word.Application
$wd.Visible = $false
$doc  = $wd.Documents.Open($docx)
$doc.SaveAs([ref]$pdf, [ref]17)
$doc.Close([ref]$false)
$wd.Quit()
Write-Host "Done: $pdf"
