' Huaci - install autostart: create a shortcut in the Startup folder.
Dim fso, sh, dir, startup, lnk, py, sc
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
dir = fso.GetParentFolderName(WScript.ScriptFullName)

py = sh.ExpandEnvironmentStrings("%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe")
If Not fso.FileExists(py) Then
    py = sh.ExpandEnvironmentStrings("%LOCALAPPDATA%\Programs\Python\Python311\pythonw.exe")
End If
If Not fso.FileExists(py) Then py = "pythonw.exe"

startup = sh.SpecialFolders("Startup")
lnk = startup & "\Huaci.lnk"
Set sc = sh.CreateShortcut(lnk)
sc.TargetPath = py
sc.Arguments = """" & dir & "\app.py"""
sc.WorkingDirectory = dir
sc.WindowStyle = 1
sc.Description = "Huaci - select text anywhere to translate"
sc.Save

MsgBox "Autostart installed:" & vbCrLf & lnk, 64, "Huaci"
