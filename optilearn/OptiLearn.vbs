' OptiLearn Silent Launcher
' Starts desktop.py via pythonw with no CMD or console window visible.
Set sh  = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
base    = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = base

Sub LogLaunch(message)
    On Error Resume Next
    Set logFile = fso.OpenTextFile(base & "\optilearn_launcher.log", 8, True)
    logFile.WriteLine Now & " " & message
    logFile.Close
    On Error GoTo 0
End Sub

' Prefer the Python bundled by the Windows installer, then the developer venv
bundledPyw = base & "\python\pythonw.exe"
venvPyw = base & "\.venv\Scripts\pythonw.exe"
If fso.FileExists(bundledPyw) Then
    selectedPyw = bundledPyw
    LogLaunch "Using bundled pythonw: " & selectedPyw
ElseIf fso.FileExists(venvPyw) Then
    selectedPyw = venvPyw
    LogLaunch "Using venv pythonw: " & selectedPyw
Else
    selectedPyw = "pythonw"
    LogLaunch "Venv pythonw missing; falling back to PATH pythonw"
End If

cmd = """" & selectedPyw & """ """ & base & "\desktop.py"""
LogLaunch "Launching: " & cmd

' Window style 1 (normal), not 0 (hidden). pythonw has no console, so nothing
' extra appears, but Windows applies a hidden style to the first window the
' program opens: with 0 the OptiLearn window ran invisibly, with no taskbar button.
On Error Resume Next
sh.Run cmd, 1, False
If Err.Number <> 0 Then
    LogLaunch "Launch failed: " & Err.Number & " " & Err.Description
    Err.Clear
End If
On Error GoTo 0
