' Huaci (划词译) - quit by sending the global hotkey Ctrl+Shift+Q.
' The app listens with a low-level keyboard hook, so this works no matter
' which window is in front.
Dim sh
Set sh = CreateObject("WScript.Shell")
WScript.Sleep 120
sh.SendKeys "^+q"
