' Double-clic : ouvre l'inventaire de ce dossier, sans fenêtre noire. Rien à installer.
' wscript et pythonw n'ont pas de terminal ; un chemin réseau \\serveur\partage convient.
Option Explicit
Dim fso, sh, base, equipe, voisin, ici, arch, py, pyz, suite, fait
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
base = fso.GetParentFolderName(WScript.ScriptFullName)
equipe = fso.GetParentFolderName(base)
ici = ""
Chercher fso.BuildPath(equipe, "@LOGICIEL@")
Chercher base
Chercher equipe
If ici = "" And equipe <> "" Then
    For Each voisin In fso.GetFolder(equipe).SubFolders
        Chercher voisin.Path
    Next
End If
If ici = "" Then
    MsgBox "@SEPARE@", 48, "Cryothèque"
    WScript.Quit 1
End If
pyz = ici & "\logiciel\cryotheque.pyz"
arch = "amd64"
If UCase(sh.Environment("Process")("PROCESSOR_ARCHITECTURE")) = "ARM64" Then arch = "arm64"
py = ici & "\logiciel\python\windows-" & arch & "\pythonw.exe"
suite = " -d """ & ici & """ ouvrir --arret-auto --fenetre"
fait = False
If fso.FileExists(py) Then fait = Lancer("""" & py & """ """ & pyz & """" & suite, 1)
If Not fait And fso.FileExists(ici & "\logiciel\windows\Cryotheque.exe") Then
    fait = Lancer("""" & ici & "\logiciel\windows\Cryotheque.exe""" & suite, 0)
End If
If Not fait Then fait = Lancer("pyw -3 -I """ & pyz & """" & suite, 1)
If fait Then
    sh.Popup "@DEMARRE@", 4, "Cryothèque", 64
Else
    MsgBox "@ABSENT@", 48, "Cryothèque"
End If

Sub Chercher(dossier)
    If ici = "" And dossier <> "" Then
        If fso.FileExists(fso.BuildPath(dossier, "logiciel\cryotheque.pyz")) Then ici = dossier
    End If
End Sub

Function Lancer(commande, vue)
    On Error Resume Next
    Err.Clear
    sh.Run commande, vue, False
    Lancer = (Err.Number = 0)
End Function
