"""Manifest of the mounted modules, checked on the runtime image (FE-009, FE-012, #129).

Contract: contracts/manifiesto.md. Needs Docker; run with:
    python3 -B -m unittest discover infra/tests
"""
import base64
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest
import uuid

RAIZ = pathlib.Path(__file__).resolve().parents[2]
# Module name -> path of the build output inside the `build` stage.
MODULOS = {"academico": "repo/apps/mf-academico/dist", "biblioteca": "repo/apps/mf-biblioteca/dist"}
HTML = "/usr/share/nginx/html"


def docker(*args, check=True):
    return subprocess.run(["docker", *args], cwd=RAIZ, capture_output=True, check=check, timeout=900)


def construir(nombre, etiqueta, salida_falsa=None):
    """Builds the runtime image; `salida_falsa` replaces the whole `build` stage."""
    # --load: CI selects a buildx builder that would otherwise keep the image out of the daemon.
    args = ["build", "--load", "--target", "runtime", "-t", etiqueta]
    # Both modules take shared packages through the named context `packages` (issues #171, #241).
    args += ["--build-context", "packages=packages"]
    if salida_falsa:
        args += ["--build-context", f"build={salida_falsa}"]
    return docker(*args, f"apps/mf-{nombre}", check=False)


@unittest.skipUnless(shutil.which("docker"), "Docker no instalado")
class TestImagenConManifiesto(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contenedores, cls.imagenes, cls.errores = {}, [], {}
        for nombre in MODULOS:
            etiqueta = f"test-manifiesto-{nombre}:{uuid.uuid4().hex[:8]}"
            r = construir(nombre, etiqueta)
            if r.returncode:
                cls.errores[nombre] = r.stderr.decode()[-2000:]
                continue
            cls.imagenes.append(etiqueta)
            cid = docker("run", "-d", "--network", "none", etiqueta).stdout.decode().strip()
            cls.contenedores[nombre] = cid
            docker("exec", cid, "sh", "-c",
                   "for i in $(seq 50); do wget -qO- http://127.0.0.1:8080/healthz && exit 0; sleep 0.1; done; exit 1")

    @classmethod
    def tearDownClass(cls):
        for cid in cls.contenedores.values():
            docker("rm", "-f", cid, check=False)
        for etiqueta in cls.imagenes:
            docker("rmi", etiqueta, check=False)

    def ejecutar(self, nombre, *cmd, check=True):
        self.assertNotIn(nombre, self.errores, self.errores.get(nombre))
        return docker("exec", self.contenedores[nombre], *cmd, check=check)

    def pedir(self, nombre, ruta, check=True):
        return self.ejecutar(nombre, "wget", "-qO-", f"http://127.0.0.1:8080{ruta}", check=check)

    def manifiesto(self, nombre):
        r = self.pedir(nombre, "/manifest.json", check=False)
        self.assertEqual(r.returncode, 0, f"la imagen de mf-{nombre} no sirve /manifest.json")
        return json.loads(r.stdout)

    def test_fe009_el_manifiesto_cumple_la_lista_blanca_del_shell(self):
        for nombre in MODULOS:
            with self.subTest(nombre):
                m = self.manifiesto(nombre)
                self.assertEqual(m["nombre"], nombre)
                self.assertEqual(m["elemento"], f"mf-{nombre}")
                self.assertRegex(m["entry"], rf"^/mf/{nombre}/mf-{nombre}\.[A-Za-z0-9_-]{{8,}}\.js$")

    def test_fe009_integrity_es_el_sha384_del_archivo_servido(self):
        for nombre in MODULOS:
            with self.subTest(nombre):
                m = self.manifiesto(nombre)
                self.assertTrue(m["entry"].startswith(f"/mf/{nombre}/"), m["entry"])
                # The edge strips /mf/<name>, so the image serves the file from its root.
                js = self.pedir(nombre, m["entry"].removeprefix(f"/mf/{nombre}")).stdout
                esperado = "sha384-" + base64.b64encode(hashlib.sha384(js).digest()).decode()
                self.assertEqual(m["integrity"], esperado)

    def test_fe009_la_imagen_publica_un_solo_js(self):
        for nombre in MODULOS:
            with self.subTest(nombre):
                js = self.ejecutar(nombre, "find", HTML, "-name", "*.js").stdout.decode().split()
                entry = self.manifiesto(nombre)["entry"].rsplit("/", 1)[1]
                self.assertEqual(js, [f"{HTML}/{entry}"])

    def test_fe012_la_imagen_no_publica_ninguna_pagina_html(self):
        for nombre in MODULOS:
            with self.subTest(nombre):
                self.assertNotEqual(self.pedir(nombre, "/index.html", check=False).returncode, 0)


@unittest.skipUnless(shutil.which("docker"), "Docker no instalado")
class TestPasoDelManifiesto(unittest.TestCase):
    """Failure and naming cases, with a minimal fake build output."""

    def construir_con(self, nombre, archivos):
        with tempfile.TemporaryDirectory() as tmp:
            dist = pathlib.Path(tmp) / MODULOS[nombre]
            dist.mkdir(parents=True)
            for ruta, texto in archivos.items():
                (dist / ruta).parent.mkdir(parents=True, exist_ok=True)
                (dist / ruta).write_text(texto)
            etiqueta = f"test-manifiesto-falso:{uuid.uuid4().hex[:8]}"
            r = construir(nombre, etiqueta, salida_falsa=tmp)
            salida = None
            if r.returncode == 0:
                self.addCleanup(docker, "rmi", etiqueta, check=False)
                salida = docker("run", "--rm", "--network", "none", etiqueta,
                                "cat", f"{HTML}/manifest.json").stdout
            return r, salida

    def test_fe009_la_compilacion_falla_si_no_hay_exactamente_un_js(self):
        casos = {"ninguno": {"styles.css": "a{}"}, "con fragmento": {"main.js": "1", "chunk-abc.js": "2"}}
        for nombre in MODULOS:
            for caso, archivos in casos.items():
                with self.subTest(f"{nombre}: {caso}"):
                    r, _ = self.construir_con(nombre, archivos)
                    self.assertNotEqual(r.returncode, 0)
                    self.assertRegex(r.stderr.decode(), r"expected exactly one \.js")

    def test_fe009_la_compilacion_falla_si_el_js_usa_import_dinamico(self):
        # What import() loads carries no integrity (contracts/manifiesto.md, R15).
        casos = {"relativo": 'import("./x.js")', "con espacios": "const m = import (url);"}
        for nombre in MODULOS:
            for caso, texto in casos.items():
                with self.subTest(f"{nombre}: {caso}"):
                    r, _ = self.construir_con(nombre, {"main.js": texto})
                    self.assertNotEqual(r.returncode, 0)
                    self.assertRegex(r.stderr.decode(), r"dynamic import\(\) is not allowed")

    def test_fe009_el_nombre_publicado_cambia_con_el_contenido(self):
        nombres = []
        for texto in ("console.log(1)", "console.log(2)"):
            r, salida = self.construir_con("academico", {"assets/index-AAAAAAAA.js": texto})
            self.assertEqual(r.returncode, 0, r.stderr.decode()[-2000:])
            nombres.append(json.loads(salida)["entry"])
        self.assertNotEqual(*nombres)
        for entry in nombres:
            self.assertTrue(re.match(r"^/mf/academico/mf-academico\.[0-9a-f]{16}\.js$", entry), entry)


if __name__ == "__main__":
    unittest.main()
