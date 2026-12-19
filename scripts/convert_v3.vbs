Dim oWord, oDoc
Dim sDocx, sPdf

sDocx = "C:\Users\admin\Desktop\Mini-Project-reconciliation\research_paper\final\OceanX_IEEE_v3.docx"
sPdf  = "C:\Users\admin\Desktop\Mini-Project-reconciliation\research_paper\final\OceanX_IEEE_v3.pdf"

Set oWord = CreateObject("Word.Application")
oWord.Visible = False
Set oDoc = oWord.Documents.Open(sDocx, False, True)
WScript.Sleep 5000
oDoc.ExportAsFixedFormat sPdf, 17
oDoc.Close False
oWord.Quit
Set oDoc = Nothing
Set oWord = Nothing
WScript.Echo "Done: " & sPdf
