# Rebuilds every report diagram in report/figures/ from the sources here. Needs Graphviz (dot, neato) and the
# project venv (OpenCV for the actor icon). Run from anywhere:  powershell -File report/figures/src/build.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$py = Resolve-Path "..\..\..\.venv\Scripts\python.exe"
& $py make_actor.py actor.png
foreach ($g in "classes", "sequence_uc04", "gantt_fyp2") {
    & $py "$g.py" "$g.dot"
}
foreach ($d in "usecase", "architecture", "classes", "state_machine", "gantt_fyp2") {
    dot -Tpdf "$d.dot" -o "..\$d.pdf"
}
neato -n -Tpdf sequence_uc04.dot -o ..\sequence_uc04.pdf
Write-Output "diagrams written to report/figures/"
