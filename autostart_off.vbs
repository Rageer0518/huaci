' Huaci - remove autostart shortcut.
Dim fso, sh, lnk
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
lnk = sh.SpecialFolders("Startup") & "\Huaci.lnk"
If fso.FileExists(lnk) Then
    fso.DeleteFile lnk
    MsgBox "Autostart removed.", 64, "Huaci"
Else
    MsgBox "Autostart was not installed.", 64, "Huaci"
End If
