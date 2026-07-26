Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

currentDir = fso.GetParentFolderName(WScript.ScriptFullName)
startupFolder = shell.SpecialFolders("Startup")
shortcutPath = startupFolder & "\CodeBuddyProxy.lnk"

Set shortcut = shell.CreateShortcut(shortcutPath)
shortcut.TargetPath = "cmd.exe"
shortcut.Arguments = "/c start_proxy.bat --no-browser"
shortcut.WorkingDirectory = currentDir
shortcut.WindowStyle = 7 ' Minimized window (SW_SHOWMINNOACTIVE) to retain screen capture permissions
shortcut.Save()

WScript.Echo "=============================================="
WScript.Echo "[Success] Shortcut successfully created!"
WScript.Echo "Startup Path: " & shortcutPath
WScript.Echo "=============================================="
