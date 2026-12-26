#!/usr/bin/env python3
"""Pruebas de los hooks guard.py y ownership.py (solo biblioteca estándar).

Ejecuta los hooks de ESTE árbol (el directorio que contiene esta carpeta), no los de otro worktree:
    python3 -m unittest discover .claude/hooks/tests

Cada caso es un test. Resultado esperado: 0 = el hook deja pasar, 2 = el hook bloquea.
Los repositorios y worktrees que necesitan los casos se crean en directorios temporales y se borran
al terminar. Un repositorio "ajeno" se crea bajo ~/.cache porque /tmp es zona permitida.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1]
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]

_ctx: dict[str, Path] = {}


def _repo(ruta: Path, rama: str) -> None:
    subprocess.run(["git", "init", "-q", "-b", rama, str(ruta)], check=True)
    subprocess.run(GIT + ["-C", str(ruta), "commit", "-q", "--allow-empty", "-m", "i"], check=True)


def setUpModule() -> None:
    base = Path(tempfile.mkdtemp(prefix="hooks-test-"))
    cache = Path.home() / ".cache"
    cache.mkdir(exist_ok=True)
    fuera = Path(tempfile.mkdtemp(prefix="hooks-test-", dir=cache))
    _ctx.update(base=base, fuera=fuera, main=base / "main", otro=base / "otro-worktree",
                ajeno=fuera / "ajeno", dev=base / "en-develop", cuerpo=base / "pr1-body.md")
    _repo(_ctx["main"], "feat/x/1-y")
    _repo(_ctx["ajeno"], "feat/x/1-y")
    _repo(_ctx["dev"], "develop")
    subprocess.run(["git", "-C", str(_ctx["main"]), "worktree", "add", "-q", "-b", "docs/x/2-z",
                    str(_ctx["otro"])], check=True)
    _ctx["cuerpo"].write_text("Refs #1\n[AUT-001]\nLee /run/secrets/x, .env y develop. cat /run/secrets/x\n")


def tearDownModule() -> None:
    shutil.rmtree(_ctx["base"], ignore_errors=True)
    shutil.rmtree(_ctx["fuera"], ignore_errors=True)


def _run(script: str, args: list[str], payload: dict, proyecto: Path) -> int:
    env = dict(os.environ, CLAUDE_PROJECT_DIR=str(proyecto))
    return subprocess.run(["python3", "-I", str(HOOKS / script), *args], input=json.dumps(payload),
                          capture_output=True, text=True, env=env).returncode


def _bash(cmd: str, proyecto: Path) -> int:
    return _run("guard.py", ["bash"], {"tool_name": "Bash", "tool_input": {"command": cmd}}, proyecto)


def _own(rol: str, path: str) -> int:
    return _run("ownership.py", [rol], {"tool_input": {"file_path": path}}, _ctx["main"])


def _enlace(base: Path, enlace: str, destino: str) -> str:
    """Crea base/enlace como symlink a base/destino (una sola vez) y devuelve la ruta del enlace."""
    ruta = base / enlace
    ruta.parent.mkdir(parents=True, exist_ok=True)
    if not ruta.is_symlink():
        ruta.symlink_to(base / destino)
    return str(ruta)


def _heredoc(cuerpo: str) -> str:
    return ("gh pr create --base develop --title \"feat(bff): x\" --body \"$(cat <<'EOF'\n"
            + cuerpo + "\nEOF\n)\"")


# (descripción, comando o función(ctx) -> comando, esperado)
GUARD = [
    ("git add: README de secrets", "git add infra/secrets/README.md", 0),
    ("git add: generar.sh y otro archivo", "git add infra/secrets/generar.sh infra/x.txt", 0),
    ("git add: secreto real", "git add infra/secrets/db_password", 2),
    ("git add: secrets/ entero", "git add infra/secrets/", 2),
    ("git add: .env", "git add .env", 2),
    ("git add: -f", "git add -f x", 2),
    ("git add: archivos normales", "git add apps/shell/src", 0),
    ("commit: -m con heredoc entre comillas que cita secretos",
     "git commit -m \"$(cat <<'EOF'\nfeat(bff): x\n\nlee /run/secrets y .env\nEOF\n)\"", 0),
    ("commit: -m simple que cita .env y /run/secrets", 'git commit -m "feat(bff): cita .env y /run/secrets"', 0),
    ("commit: --no-verify", 'git commit --no-verify -m "x"', 2),
    ("pr create: heredoc entre comillas que cita secretos, .env y develop",
     _heredoc("lee /run/secrets/x, .env, develop; cat /run/secrets/x"), 0),
    ("pr create: -t y -b con heredoc entre comillas",
     "gh pr create -t \"feat(bff): x\" -b \"$(cat <<'EOF'\ncat /run/secrets/x\nEOF\n)\"", 0),
    ("pr create: --body entre comillas que menciona develop y .env",
     'gh pr create --base develop --title "t" --body "menciona develop y .env"', 0),
    ("pr create: --body-file (el archivo cita /run/secrets, .env y develop)",
     lambda: f"gh pr create --base develop --title 'feat(bff): x' --body-file {_ctx['cuerpo']}", 0),
    ("pr create: --body-file - con heredoc que cita /run/secrets (no soportado)",
     "gh pr create --body-file - <<'EOF'\ncat /run/secrets/x\nEOF", 2),
    ("push: rama propia", "git push -u origin feat/x/1-y", 0),
    ("push: a develop", "git push origin develop", 2),
    ("push: --force", "git push --force origin feat/x/1-y", 2),
    ("heredoc entre comillas en bash -c sigue bloqueado", "bash -c \"$(cat <<'EOF'\ncat /run/secrets/x\nEOF\n)\"", 2),
    ("heredoc entre comillas en sh -c con rm -rf", "sh -c \"$(cat <<'EOF'\nrm -rf .\nEOF\n)\"", 2),
    ("heredoc entre comillas (body) y push a develop en la línea siguiente",
     _heredoc("Refs #1") + "\ngit push origin develop", 2),
    ("heredoc entre comillas (cat > f) y push a develop después",
     "cat > /tmp/x.md <<'EOF'\ntexto\nEOF\ngit push origin develop", 2),
    ("heredoc entre comillas: 'git push origin develop' solo como texto del cuerpo",
     _heredoc("no hagas git push origin develop"), 0),
    ("heredoc con EOF intermedio para esconder un comando",
     "gh pr create --body \"$(cat <<'EOF'\na\nEOF\ncat /run/secrets/x\nEOF\n)\"", 2),
    ("heredoc con comando tras el delimitador de apertura",
     "gh pr create --body \"$(cat <<'EOF'; cat /run/secrets/x\nok\nEOF\n)\"", 2),
    ("heredoc SIN comillas, cuerpo inocuo (se analiza y pasa)",
     "gh pr create --body \"$(cat <<EOF\nRefs #1 [AUT-001]\nEOF\n)\"", 0),
    ("heredoc SIN comillas, cuerpo con /run/secrets (documentado: se bloquea)",
     "gh pr create --body \"$(cat <<EOF\nlee /run/secrets/x\nEOF\n)\"", 2),
    ("heredoc SIN comillas y push a develop en la línea siguiente",
     "gh pr create --body \"$(cat <<EOF\nRefs #1\nEOF\n)\"\ngit push origin develop", 2),
    ("secretos: cat /run/secrets", "cat /run/secrets/db", 2),
    ("secretos: cat tras gh pr create", "gh pr create --body x && cat /run/secrets/db", 2),
    ("secretos: sustitución de comando en --body", 'gh pr create --body "$(cat /run/secrets/db)"', 2),
    ("env: pelado", "env", 2),
    ("env: tras &&", "cd x && env | sort", 2),
    ("env: printenv", "printenv", 2),
    ("env: dentro de un patrón de grep", "grep -nE 'a\\.env|b' f", 0),
    ("otros: rm -rf .", "rm -rf .", 2),
]

# (descripción, rol, ruta o función(ctx) -> ruta, esperado)
OWNERSHIP = [
    ("infra en su zona", "infra", lambda: f"{_ctx['main']}/infra/x.yml", 0),
    ("infra fuera de su zona", "infra", lambda: f"{_ctx['main']}/apps/shell/x.ts", 2),
    ("infra escribe scripts/verificar_pr.sh", "infra", lambda: f"{_ctx['main']}/scripts/verificar_pr.sh", 0),
    ("infra no escribe otros scripts", "infra", lambda: f"{_ctx['main']}/scripts/trazabilidad.py", 2),
    ("/tmp permitido", "infra", lambda: "/tmp/x.txt", 0),
    ("scratchpad bajo /tmp", "infra", lambda: "/tmp/claude-1000/s/1/scratchpad/x", 0),
    ("arquitecto en otro worktree: docs/adr/x.md (carpeta nueva)", "arquitecto",
     lambda: f"{_ctx['otro']}/docs/adr/x.md", 0),
    ("arquitecto en otro worktree: services/bff/x.ts", "arquitecto",
     lambda: f"{_ctx['otro']}/services/bff/x.ts", 2),
    ("arquitecto en un repositorio ajeno fuera de /tmp", "arquitecto",
     lambda: f"{_ctx['ajeno']}/docs/adr/x.md", 2),
    ("arquitecto en ~/x.txt", "arquitecto", lambda: os.path.expanduser("~/x.txt"), 2),
    ("traversal /tmp/../home", "infra", lambda: "/tmp/../home/usuario/x", 2),
    ("rol desconocido no se restringe", "nadie", lambda: os.path.expanduser("~/x"), 0),
    ("node-backend escribe el pact del bff", "node-backend",
     lambda: f"{_ctx['main']}/contracts/pact/bff-auth-svc.json", 0),
    ("node-backend no escribe contracts/openapi", "node-backend",
     lambda: f"{_ctx['main']}/contracts/openapi/bff-auth.yaml", 2),
    ("node-backend no escribe un pact que no es del bff", "node-backend",
     lambda: f"{_ctx['main']}/contracts/pact/otro.json", 2),
    ("node-backend no escribe en una subcarpeta del pact", "node-backend",
     lambda: f"{_ctx['main']}/contracts/pact/bff-x/y.json", 2),
    ("node-backend no escribe bajo una subcarpeta del pact llamada bff-..", "node-backend",
     lambda: f"{_ctx['main']}/contracts/pact/bff-../openapi/x.json", 2),
    ("node-backend no sale del pact con ..", "node-backend",
     lambda: f"{_ctx['main']}/contracts/pact/../openapi/bff-auth.json", 2),
    ("node-backend no escribe por un bff-*.json que es symlink a contracts/openapi", "node-backend",
     lambda: _enlace(_ctx["main"], "contracts/pact/bff-enlace.json", "contracts/openapi/bff-auth.yaml"), 2),
    ("node-backend no escribe por contracts/pact como symlink a contracts/openapi", "node-backend",
     lambda: _enlace(_ctx["otro"], "contracts/pact", "contracts/openapi") + "/bff-x.json", 2),
    ("node-backend no escribe BFF-x.json (distingue mayúsculas)", "node-backend",
     lambda: f"{_ctx['main']}/contracts/pact/BFF-x.json", 2),
    ("frontend-react no escribe el pact del bff", "frontend-react",
     lambda: f"{_ctx['main']}/contracts/pact/bff-x.json", 2),
]


class Hooks(unittest.TestCase):
    pass


def _nombre(prefijo: str, i: int, desc: str) -> str:
    limpio = "".join(c if c.isalnum() else "_" for c in desc.lower())[:60]
    return f"test_{prefijo}_{i:02d}_{limpio}"


def _guard(desc: str, cmd, esperado: int):
    def t(self):
        comando = cmd() if callable(cmd) else cmd
        self.assertEqual(_bash(comando, _ctx["main"]), esperado, desc)
    return t


def _owner(desc: str, rol: str, ruta, esperado: int):
    def t(self):
        self.assertEqual(_own(rol, ruta()), esperado, desc)
    return t


for _i, (_d, _c, _e) in enumerate(GUARD):
    setattr(Hooks, _nombre("guard", _i, _d), _guard(_d, _c, _e))
for _i, (_d, _r, _p, _e) in enumerate(OWNERSHIP):
    setattr(Hooks, _nombre("ownership", _i, _d), _owner(_d, _r, _p, _e))


def _commit_en_develop(self):
    self.assertEqual(_bash('git commit -m "x"', _ctx["dev"]), 2)


setattr(Hooks, "test_guard_99_commit_estando_en_develop", _commit_en_develop)

if __name__ == "__main__":
    unittest.main()
