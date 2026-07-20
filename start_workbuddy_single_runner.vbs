Set shell = CreateObject("WScript.Shell")
shell.Run "pythonw.exe """ & Replace(WScript.ScriptFullName, "start_workbuddy_single_runner.vbs", "workbuddy_single_runner.py") & """", 0, False
