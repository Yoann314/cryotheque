"""Lance tous les tests en parallèle : python -m outils.essais

Chaque test tourne une fois ; ils sont répartis en lots, un processus par lot. Sur GitHub, chaque échec est
aussi écrit en annotation, lisible sans ouvrir le journal.
"""
import os
import re
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]


def noms(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from noms(test)
        else:
            yield test.id()


def lancer(lot):
    env = {**os.environ, "PYTHONPATH": str(RACINE), "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, "-P", "-m", "unittest", *lot], cwd=RACINE, env=env, text=True,
                          encoding="utf-8", errors="replace", stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def main():
    os.chdir(RACINE)
    tests = sorted(noms(unittest.defaultTestLoader.discover("tests", top_level_dir=".")))
    processus = max(2, os.cpu_count() or 2)
    nombre = min(len(tests), processus * 4)
    with ThreadPoolExecutor(processus) as equipe:
        resultats = list(equipe.map(lancer, [tests[i::nombre] for i in range(nombre)]))
    faits, echecs = 0, 0
    for r in resultats:
        faits += sum(int(n) for n in re.findall(r"^Ran (\d+) test", r.stdout, re.M))
        if not r.returncode:
            continue
        echecs += 1
        print(r.stdout)
        if os.environ.get("GITHUB_ACTIONS"):
            for bloc in re.split(r"^={70}$", r.stdout, flags=re.M)[1:]:
                texte = bloc.split("\nRan ")[0].strip()
                titre, detail = texte.split("\n", 1)[0], texte[-1200:]
                propre = detail.replace("%", "%25").replace("\r", "").replace("\n", "%0A")
                print(f"::error title={titre.split(' ')[1] if ' ' in titre else 'test'}::{propre}")
    print(f"{faits} tests sur {len(tests)}, {echecs} lot(s) en échec")
    return 1 if echecs or faits != len(tests) else 0


if __name__ == "__main__":
    sys.exit(main())
