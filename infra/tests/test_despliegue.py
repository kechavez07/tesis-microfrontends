"""The VPS uses a bio-svc image loaded by hand (`docker save` / `docker load`), never a pulled one.

deploy.sh and rollback.sh run for real, from a copy whose BASE is a temporary directory, with a
fake `docker` in PATH that records every call. Nothing here reaches Docker or a server.
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
COMPOSE = RAIZ / "infra" / "compose"
ETIQUETA = "ec.tesis.carga=manual"
ANTERIOR, ACTUAL, NUEVO = "a" * 40, "b" * 40, "c" * 40

# `docker image inspect X` fails when X is listed in $AUSENTES, and prints $CARGA when asked for the
# label. `docker run ... app/fakes` exits 1 for the images in $CON_FAKES, or $RUN_EXIT if it is set
# (the check itself could not run). Everything else succeeds.
DOCKER_FALSO = """#!/usr/bin/env bash
echo "docker $*" >> "$REGISTRO"
if [ "$1 $2" = "image inspect" ]; then
  for imagen in "${@:3}"; do
    case " $AUSENTES " in *" $imagen "*) echo "Error: No such image: $imagen" >&2; exit 1;; esac
  done
  case "$*" in *ec.tesis.carga*) echo "$CARGA";; esac
fi
if [ "$1" = run ]; then
  [ -n "$RUN_EXIT" ] && exit "$RUN_EXIT"
  case "$*" in
    *app/fakes*) for imagen in $CON_FAKES; do
                   case " $* " in *" $imagen "*) exit 1;; esac
                 done;;
  esac
fi
[ "$1" = create ] && echo contenedor
exit 0
"""


class Vps:
    """A throwaway /opt/plataforma with releases ANTERIOR (previous) and ACTUAL (current)."""

    def __init__(self, raiz):
        self.base = raiz / "plataforma"
        self.registro = raiz / "llamadas.log"
        self.bin = raiz / "fake-bin"
        (self.base / "bin").mkdir(parents=True)
        self.bin.mkdir()
        for nombre in ("deploy.sh", "rollback.sh", "comprobar-bio-svc.sh"):
            original = (RAIZ / "infra/vps/bin" / nombre).read_text()
            copia = original.replace("BASE=/opt/plataforma", f"BASE={self.base}")
            assert copia != original or nombre.startswith("comprobar"), \
                f"{nombre} no longer declares BASE=/opt/plataforma"
            self.ejecutable(self.base / "bin" / nombre, copia)
        self.ejecutable(self.base / "bin/backup.sh", '#!/usr/bin/env bash\necho "backup $*" >> "$REGISTRO"\n')
        self.ejecutable(self.bin / "docker", DOCKER_FALSO)
        self.ejecutable(self.bin / "curl", '#!/usr/bin/env bash\nexit "${CURL_EXIT:-0}"\n')
        self.ejecutable(self.bin / "sleep", "#!/usr/bin/env bash\nexit 0\n")  # healthcheck retries
        (self.base / "plataforma.env").write_text(
            "REGISTRY=ghcr.io/x/y\nDOMINIO=localhost\nACME_EMAIL=a@b.c\nSECRETS_DIR=/nada\n"
            "BIO_UMBRAL_TAU=0.5\nHEALTH_URL=https://localhost/bff/health\n"
        )
        for sha in (ANTERIOR, ACTUAL):
            (self.base / "releases" / sha).mkdir(parents=True)
        (self.base / "current.sha").write_text(f"{ACTUAL}\n")
        (self.base / "previous.sha").write_text(f"{ANTERIOR}\n")

    @staticmethod
    def ejecutable(ruta, texto):
        ruta.write_text(texto)
        ruta.chmod(0o755)

    def correr(self, script, *args, ausentes=(), sano=True, con_fakes=(), carga="manual", run_exit=""):
        entorno = {k: v for k, v in os.environ.items() if k != "DEPLOY_LOCK_HELD"}
        entorno.update(PATH=f"{self.bin}:{entorno['PATH']}", REGISTRO=str(self.registro),
                       AUSENTES=" ".join(ausentes), CURL_EXIT="0" if sano else "22",
                       CON_FAKES=" ".join(con_fakes), CARGA=carga, RUN_EXIT=run_exit)
        return subprocess.run(["bash", str(self.base / "bin" / script), *args],
                              env=entorno, capture_output=True, text=True, timeout=60)

    def llamadas(self):
        return self.registro.read_text().splitlines() if self.registro.exists() else []

    def estado(self):
        return tuple((self.base / f).read_text().strip() for f in ("current.sha", "previous.sha"))


class CasoVps(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.vps = Vps(pathlib.Path(tmp.name))


class TestDeploy(CasoVps):
    def test_sin_la_imagen_cargada_falla_antes_de_respaldar_y_migrar(self):
        r = self.vps.correr("deploy.sh", NUEVO, ausentes=[f"bio-svc:{NUEVO}"])
        salida = r.stdout + r.stderr
        self.assertNotEqual(r.returncode, 0, salida)
        self.assertIn(f"bio-svc:{NUEVO}", salida)
        self.assertIn("docker load", salida, "el error no dice cómo resolverlo")
        tocado = [c for c in self.vps.llamadas() if re.search(r"^backup| run | up ", c)]
        self.assertEqual(tocado, [], "respaldó, migró o arrancó sin la imagen")
        self.assertEqual(self.vps.estado(), (ACTUAL, ANTERIOR))
        self.assertFalse((self.vps.base / "releases" / NUEVO).exists(), "dejó un release a medias")

    def test_healthcheck_fallido_vuelve_al_release_en_ejecucion(self):
        r = self.vps.correr("deploy.sh", NUEVO, sano=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(f"releases/{ACTUAL}/", "\n".join(self.vps.llamadas()))
        self.assertEqual(self.vps.estado(), (ACTUAL, ANTERIOR))

    def test_healthcheck_fallido_sin_la_imagen_anterior_lo_dice(self):
        r = self.vps.correr("deploy.sh", NUEVO, sano=False, ausentes=[f"bio-svc:{ACTUAL}"])
        salida = r.stdout + r.stderr
        self.assertNotEqual(r.returncode, 0, salida)
        self.assertIn(f"falta la imagen bio-svc:{ACTUAL}", salida)
        self.assertIn("NO SE PUDO VOLVER", salida)
        self.assertNotIn(f"releases/{ACTUAL}/", "\n".join(self.vps.llamadas()))
        self.assertEqual(self.vps.estado(), (ACTUAL, ANTERIOR))

    def test_con_la_imagen_cargada_despliega(self):
        r = self.vps.correr("deploy.sh", NUEVO)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        llamadas = "\n".join(self.vps.llamadas())
        self.assertIn(f"backup pre-{NUEVO}", llamadas)
        self.assertIn("run --rm bio-migrate", llamadas)
        self.assertEqual(self.vps.estado(), (NUEVO, ACTUAL))

    def test_la_limpieza_no_borra_las_imagenes_cargadas_a_mano(self):
        """A pruned bio-svc image cannot be pulled again, and the rollback needs it."""
        self.vps.correr("deploy.sh", NUEVO)
        prunes = [c for c in self.vps.llamadas() if c.startswith("docker image prune")]
        self.assertEqual(len(prunes), 1)
        self.assertIn(f"label!={ETIQUETA}", prunes[0])


class TestRollback(CasoVps):
    def test_manual_sin_la_imagen_anterior_no_cambia_el_estado(self):
        r = self.vps.correr("rollback.sh", ausentes=[f"bio-svc:{ANTERIOR}"])
        salida = r.stdout + r.stderr
        self.assertNotEqual(r.returncode, 0, salida)
        self.assertIn(f"bio-svc:{ANTERIOR}", salida)
        self.assertIn("docker load", salida)
        self.assertEqual([c for c in self.vps.llamadas() if " up " in c], [])
        self.assertEqual(self.vps.estado(), (ACTUAL, ANTERIOR))

    def test_manual_sin_el_release_en_disco_no_cambia_el_estado(self):
        shutil.rmtree(self.vps.base / "releases" / ANTERIOR)
        r = self.vps.correr("rollback.sh")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.vps.estado(), (ACTUAL, ANTERIOR))

    def test_manual_con_la_imagen_vuelve_al_release_anterior(self):
        r = self.vps.correr("rollback.sh")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"releases/{ANTERIOR}/", "\n".join(self.vps.llamadas()))
        self.assertEqual(self.vps.estado(), (ANTERIOR, ACTUAL))


class TestImagenDePrueba(CasoVps):
    """runtime-ci is the last stage, so a build without `--target` yields it: its fake comparator
    would accept fake faces. Both scripts reject it before writing or touching anything.
    """

    SCRIPTS = (("deploy.sh", (NUEVO,), NUEVO), ("rollback.sh", (), ANTERIOR),
               ("rollback.sh", (ANTERIOR,), ANTERIOR))

    def rechazos(self, **caso):
        """Run each script against a rejected image; yield its output once nothing was touched."""
        for script, args, sha in self.SCRIPTS:
            with self.subTest(script=script, args=args), tempfile.TemporaryDirectory() as tmp:
                vps = Vps(pathlib.Path(tmp))
                opciones = dict(caso)
                if opciones.pop("fakes", False):
                    opciones["con_fakes"] = [f"bio-svc:{sha}"]
                r = vps.correr(script, *args, **opciones)
                salida = r.stdout + r.stderr
                self.assertNotEqual(r.returncode, 0, salida)
                tocado = [c for c in vps.llamadas()
                          if not c.startswith(("docker image inspect ", "docker run --rm --network none "))]
                self.assertEqual(tocado, [], "tocó algo con una imagen rechazada")
                self.assertEqual(vps.estado(), (ACTUAL, ANTERIOR))
                self.assertFalse((vps.base / "releases" / NUEVO).exists(), "dejó un release a medias")
                yield sha, salida

    def assert_es_de_prueba(self, sha, salida):
        self.assertIn(f"bio-svc:{sha} es una imagen de prueba", salida)
        self.assertIn("--target runtime", salida)
        self.assertNotIn("falta la imagen", salida)

    def test_rechaza_una_imagen_que_contiene_app_fakes(self):
        """The content decides: even with the right label, app/fakes is enough to reject."""
        for sha, salida in self.rechazos(fakes=True):
            self.assert_es_de_prueba(sha, salida)

    def test_rechaza_la_etiqueta_de_runtime_ci(self):
        for sha, salida in self.rechazos(carga="ci"):
            self.assert_es_de_prueba(sha, salida)

    def test_rechaza_una_imagen_sin_la_etiqueta_manual(self):
        for sha, salida in self.rechazos(carga=""):
            self.assertIn(f"bio-svc:{sha}", salida)
            self.assertIn("--target runtime", salida)
            self.assertNotIn("falta la imagen", salida)

    def test_rechaza_si_la_comprobacion_no_se_puede_ejecutar(self):
        """125 is what `docker run` returns when it cannot start the container."""
        for sha, salida in self.rechazos(run_exit="125"):
            self.assertIn(f"no se pudo comprobar bio-svc:{sha}", salida)
            self.assertNotIn("falta la imagen", salida)

    def test_una_imagen_ausente_no_se_confunde_con_una_de_prueba(self):
        r = self.vps.correr("deploy.sh", NUEVO, ausentes=[f"bio-svc:{NUEVO}"])
        salida = r.stdout + r.stderr
        self.assertIn(f"falta la imagen bio-svc:{NUEVO}", salida)
        self.assertNotIn("imagen de prueba", salida)

    def test_el_contenido_se_mira_en_un_contenedor_desechable_sin_red(self):
        r = self.vps.correr("deploy.sh", NUEVO)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        comprobaciones = [c for c in self.vps.llamadas() if "app/fakes" in c]
        self.assertEqual(len(comprobaciones), 1, "no comprobó el contenido de la imagen")
        self.assertTrue(comprobaciones[0].startswith("docker run --rm --network none "), comprobaciones[0])
        self.assertIn(f"bio-svc:{NUEVO}", comprobaciones[0])
        # Never downloads, and does not depend on the image's ENTRYPOINT.
        self.assertIn(" --pull never ", comprobaciones[0])
        self.assertIn(f" --entrypoint test bio-svc:{NUEVO} ! -e /app/app/fakes", comprobaciones[0])


class TestImagenManual(unittest.TestCase):
    def test_la_etapa_runtime_lleva_la_etiqueta_que_excluye_la_limpieza(self):
        texto = (RAIZ / "services/bio-svc/Dockerfile").read_text()
        etapas = re.split(r"^(?=FROM )", texto, flags=re.M)
        runtime = next(e for e in etapas if e.startswith("FROM deps AS runtime\n"))
        self.assertIn(f"LABEL {ETIQUETA}", runtime)

    def test_la_etapa_runtime_ci_sobrescribe_la_etiqueta(self):
        texto = (RAIZ / "services/bio-svc/Dockerfile").read_text()
        etapas = re.split(r"^(?=FROM )", texto, flags=re.M)
        runtime_ci = next(e for e in etapas if e.startswith("FROM runtime AS runtime-ci\n"))
        self.assertRegex(runtime_ci, r"(?m)^LABEL ec\.tesis\.carga=ci$")

    @unittest.skipUnless(shutil.which("docker"), "docker no instalado")
    def test_produccion_usa_la_imagen_local_de_bio_svc_sin_descargarla(self):
        """`pull` without `pull_policy: never` fails on an image that only exists locally."""
        env = {**os.environ, "REGISTRY": "ghcr.io/x/y", "TAG": NUEVO, "SECRETS_DIR": "/nada",
               "DOMINIO": "localhost", "ACME_EMAIL": "a@b.c"}
        salida = subprocess.run(
            ["docker", "compose", "-f", str(COMPOSE / "docker-compose.yml"),
             "-f", str(COMPOSE / "docker-compose.prod.yml"), "--profile", "migrate",
             "config", "--format", "json"],
            env=env, capture_output=True, text=True, check=True,
        ).stdout
        servicios = json.loads(salida)["services"]
        for nombre in ("bio-svc", "bio-migrate"):
            with self.subTest(nombre):
                self.assertEqual(servicios[nombre]["image"], f"bio-svc:{NUEVO}")
                self.assertEqual(servicios[nombre].get("pull_policy"), "never")
        # The rest still comes from GHCR.
        self.assertEqual(servicios["auth-svc"]["image"], f"ghcr.io/x/y/auth-svc:{NUEVO}")
        self.assertNotIn("pull_policy", servicios["auth-svc"])


if __name__ == "__main__":
    unittest.main()
