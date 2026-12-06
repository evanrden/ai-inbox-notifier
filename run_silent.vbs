' ── Run the Email Notifier silently (no console window) ──
' Logs still go to email_notifier.log in this folder.
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
shell.CurrentDirectory = fso.GetParentFolderName(WScript.ScriptFullName)
shell.Run "pythonw.exe main.py", 0, False
