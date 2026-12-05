' Huaci (划词译) - launch silently, no console window.
' Double-click this file. If pythonw.exe is not on PATH, falls back to the
' per-user Python install (%LOCALAPPDATA%\Programs\Python\Python312).
Dim fso, sh, dir, py
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = dir

On Error Resume Next
sh.Run "pythonw.exe """ & dir & "\app.py""", 0, False
If Err.Number = 0 Then WScript.Quit 0
Err.Clear

py = sh.ExpandEnvironmentStrings("%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe")
If fso.FileExists(py) Then
    sh.Run """" & py & """ """ & dir & "\app.py""", 0, False
    WScript.Quit 0
End If

py = sh.ExpandEnvironmentStrings("%LOCALAPPDATA%\Programs\Python\Python311\pythonw.exe")
If fso.FileExists(py) Then
    sh.Run """" & py & """ """ & dir & "\app.py""", 0, False
    WScript.Quit 0
End If

MsgBox "pythonw.exe not found. Please install Python 3.10+ first.", 48, "Huaci"
