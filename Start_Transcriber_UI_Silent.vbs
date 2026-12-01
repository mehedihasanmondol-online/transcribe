Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
ScriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
WshShell.CurrentDirectory = ScriptDir

PythonExe = "pythonw.exe"
If fso.FileExists(ScriptDir & "\.venv\Scripts\pythonw.exe") Then
    PythonExe = """" & ScriptDir & "\.venv\Scripts\pythonw.exe"""
ElseIf fso.FileExists(ScriptDir & "\venv\Scripts\pythonw.exe") Then
    PythonExe = """" & ScriptDir & "\venv\Scripts\pythonw.exe"""
End If

WshShell.Run PythonExe & " gui_app.py", 0, False
