Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
venvPython = scriptDir & "\.venv\Scripts\pythonw.exe"
If fso.FileExists(venvPython) Then
    pyBin = """" & venvPython & """"
Else
    pyBin = "pythonw"
End If
shell.Run pyBin & " """ & scriptDir & "\main.py""", 0, False
