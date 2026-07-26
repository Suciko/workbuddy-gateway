Set shell = CreateObject("WScript.Shell")
' 获取当前脚本的完整路径，并取得其父文件夹目录
currentDir = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
shell.CurrentDirectory = currentDir
' 运行 bat 文件，7 代表最小化且不激活窗口，这样既不会打扰用户，也能保留 Windows 屏幕截图（GDI）权限
shell.Run "cmd.exe /c start_proxy.bat --no-browser", 7, false
