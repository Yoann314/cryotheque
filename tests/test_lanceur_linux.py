"""Vérifie le choix du moteur du lanceur Linux sans démarrer le serveur."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from outils import construire


@unittest.skipUnless(os.name == "posix", "Interpréteur POSIX requis")
class LanceurLinux(unittest.TestCase):
    def test_python_portable_selon_architecture(self):
        for architecture, portable in (("x86_64", "x86_64"), ("aarch64", "aarch64")):
            with self.subTest(architecture=architecture), tempfile.TemporaryDirectory() as dossier:
                racine = Path(dossier)

                def executable(chemin, contenu):
                    chemin.parent.mkdir(parents=True, exist_ok=True)
                    chemin.write_text("#!/bin/sh\n" + contenu, encoding="utf-8")
                    chemin.chmod(0o755)
                    return chemin

                executable(racine / "bin" / "uname", f"echo {architecture}\n")
                executable(racine / "logiciel" / "python" / f"linux-{portable}" / "bin" / "python3.14",
                           'printf "%s\\n" "$@" > "$TRACE_LANCEUR"\n')
                lanceur = racine / "Ouvrir Cryothèque (Linux).sh"
                lanceur.write_text(construire.lanceur(construire.UNIX, "linux"), encoding="utf-8")
                trace = racine / "trace"
                env = dict(os.environ, PATH=str(racine / "bin") + os.pathsep + os.defpath,
                           TRACE_LANCEUR=str(trace))
                subprocess.run(["/bin/sh", str(lanceur)], env=env, check=True, timeout=10)
                self.assertEqual(trace.read_text().splitlines(),
                                 ["-I", str(racine / "logiciel" / "cryotheque.pyz"), "-d", str(racine),
                                  "ouvrir", "--arret-auto"])
