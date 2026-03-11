' run_hidden.vbs
' Launches run_agent.bat with no visible console window.
' Point Windows Task Scheduler at THIS file instead of the .bat directly.
Dim batPath, shell
batPath = Replace(WScript.ScriptFullName, "run_hidden.vbs", "run_agent.bat")
Set shell = CreateObject("WScript.Shell")
shell.Run """" & batPath & """", 0, False
