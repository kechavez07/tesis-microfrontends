"""R15: las imágenes base llevan versión mayor.menor.parche (issue #26, tarea 4). python3 -B -m unittest discover infra/tests"""
import pathlib
import re
import subprocess
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
# PostgreSQL versiona como mayor.menor desde la 10 (16.16); el resto, mayor.menor.parche.
PATRON = re.compile(
    r"(?<![\w/.-])(?:(?:caddy|redis|node|python|php|composer|nginxinc/nginx-unprivileged):(?!\d+\.\d+\.\d+)"
    r"|postgres:(?!\d+\.\d+(?!\.\d))"
    # Temurin tags carry the build number: 21.0.13_11 or 21.0.13.1_2.
    r"|eclipse-temurin:(?!\d+\.\d+\.\d+(?:\.\d+)?_\d+-))[\w.-]+"
)


def archivos():
    out = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True, check=True).stdout.split()
    for f in out:
        p = pathlib.Path(f)
        if p.name.startswith("Dockerfile") or p.suffix in (".yml", ".yaml", ".sh"):
            if not f.startswith("infra/tests/"):
                yield RAIZ / f


class TestVersiones(unittest.TestCase):
    def test_r15_imagenes_base_con_version_de_parche(self):
        flojas = []
        for f in archivos():
            for n, linea in enumerate(f.read_text().splitlines(), 1):
                if linea.lstrip().startswith("#"):
                    continue
                for m in PATRON.finditer(linea):
                    flojas.append(f"{f.relative_to(RAIZ)}:{n}: {m.group(0)}")
        self.assertEqual(flojas, [], "imágenes sin versión de parche:\n" + "\n".join(flojas))


if __name__ == "__main__":
    unittest.main()
