#!/usr/bin/env python3
"""Hook PreToolUse de tesis-microfrontends.

Bloquea (exit 2, el mensaje vuelve a Claude) acciones que rompen las reglas
D1-D12 del CLAUDE.md raíz:
  - modo `files`: rutas y contenidos prohibidos en Write/Edit/MultiEdit.
  - modo `bash`: comandos que saltan revisiones o exponen secretos.

Solo usa la biblioteca estándar de Python 3.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import PurePosixPath

PROJECT = os.environ.get("CLAUDE_PROJECT_DIR", os.getcwd())


def block(msg: str) -> None:
    print(f"[guard tesis] BLOQUEADO: {msg}", file=sys.stderr)
    sys.exit(2)


def rel(path: str) -> str:
    try:
        r = os.path.relpath(os.path.abspath(path), PROJECT)
    except ValueError:
        r = path
    return r.replace(os.sep, "/")


def is_test(path: str) -> bool:
    p = path.lower()
    return bool(re.search(r"(^|/)(tests?|__tests__|spec|e2e)/|\.(test|spec)\.|_test\.|test_", p))


# ---------------------------------------------------------------- archivos
SECRET_PATH = [
    (re.compile(r"(^|/)\.env(\.(?!example$)[^/]+)?$"), "archivos .env (usa .env.example sin valores reales)"),
    (re.compile(r"(^|/)\.?secrets/(?!README\.md$|\.gitkeep$|generar\.sh$)"), "secretos (los genera la persona con infra/secrets/generar.sh, no el agente)"),
    (re.compile(r"^/opt/plataforma/"), "archivos del VPS"),
    (re.compile(r"\.(pem|key|p12|pfx|jks)$"), "material criptográfico"),
    (re.compile(r"(^|/)id_(rsa|ecdsa|ed25519)"), "claves SSH"),
    (re.compile(r"(^|/)facial_data/"), "facial_data/ (hallazgo #2 de LoginSWS)"),
]
IMAGE_EXT = re.compile(r"\.(jpe?g|png|webp|bmp|gif|tiff?)$", re.I)
BIO_DIR = re.compile(r"(^|/)(services/|[^/]*(face|facial|rostro|frames?|biometr)[^/]*/)", re.I)
DUMP_EXT = re.compile(r"\.(npy|npz|pkl|pickle|pt|onnx)$", re.I)

CONTENT_RULES = [
    # (regex, mensaje, aplica_a(path) -> bool)
    (re.compile(r"(local|session)Storage[^\n]{0,80}(token|jwt|bearer|access|auth|sid)", re.I),
     "credenciales en localStorage/sessionStorage (R1: ningún token en el navegador)",
     lambda p: not p.endswith(".md")),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
     "clave privada en el código (R12: solo Docker secrets)",
     lambda p: True),
    (re.compile(r"https?://(cdn\.jsdelivr\.net|unpkg\.com|cdnjs\.cloudflare\.com|esm\.sh|esm\.run)", re.I),
     "dependencia desde CDN (R15: activos locales con versión fijada y SRI)",
     lambda p: p.startswith("apps/") and not p.endswith(".md")),
    (re.compile(r"algorithms?\s*[=:]\s*\[?[^\]\n]{0,40}['\"](none|HS256|HS384|HS512)['\"]", re.I),
     "algoritmo JWT no permitido (contracts/token-interno/contrato.md: solo ES256)",
     lambda p: p.startswith("services/") and not is_test(p)),
    (re.compile(r"(SECRET_KEY|JWT_SECRET|SECRET|PASSWORD|API_KEY)\s*[:=]\s*['\"][^'\"\s]{4,}['\"]"),
     "secreto con valor literal (R12; hallazgo #5 de LoginSWS). Léelo de /run/secrets/*",
     lambda p: (p.startswith("services/") or p.startswith("apps/")) and not is_test(p) and not p.endswith(".md")),
    (re.compile(r"cv2\.imwrite|\.save\(\s*['\"f]|imageio\.(v\d\.)?imwrite|tempfile\.|NamedTemporaryFile"),
     "escritura de imágenes o archivos temporales en bio-svc (R8: imágenes solo en memoria)",
     lambda p: p.startswith("services/bio-svc/") and p.endswith(".py")),
    (re.compile(r"docs_url\s*=\s*['\"]/"),
     "Swagger expuesto (R15; hallazgo #16). Usa docs_url=None en producción o condiciónalo al entorno",
     lambda p: p.startswith("services/") and p.endswith(".py") and not is_test(p)),
]


def new_text(tool: str, ti: dict) -> str:
    if tool == "Write":
        return ti.get("content", "") or ""
    if tool == "Edit":
        return ti.get("new_string", "") or ""
    if tool == "MultiEdit":
        return "\n".join(e.get("new_string", "") or "" for e in ti.get("edits", []))
    if tool == "NotebookEdit":
        return ti.get("new_source", "") or ""
    return ""


def check_files(data: dict) -> None:
    tool = data.get("tool_name", "")
    ti = data.get("tool_input", {}) or {}
    path = ti.get("file_path") or ti.get("notebook_path") or ""
    if not path:
        return
    p = rel(path)

    for rx, why in SECRET_PATH:
        if rx.search(p):
            block(f"no se escribe en {p}: {why}.")

    if IMAGE_EXT.search(p) and BIO_DIR.search(p):
        block(f"{p}: no se guardan imágenes en servicios ni en carpetas faciales (R8, D10).")

    if p.startswith("services/bio-svc/") and DUMP_EXT.search(p) and not p.startswith("services/bio-svc/models/"):
        block(f"{p}: volcados de arrays/embeddings no se escriben al repo (R8). "
              "Los pesos de modelos van en services/bio-svc/models/ y se versionan aparte.")

    text = new_text(tool, ti)
    if not text:
        return
    for rx, why, applies in CONTENT_RULES:
        if applies(p) and rx.search(text):
            block(f"{p}: {why}.")


# ---------------------------------------------------------------- bash
BASH_RULES = [
    (re.compile(r"\bgit\s+commit\b[^;&|]*(--no-verify|\s-[a-zA-Z]*n\b)"),
     "git commit sin hooks: GGA debe revisar cada commit. Corrige lo que señale."),
    (re.compile(r"\bgit\s+push\b[^;&|]*(\s--force(?!-with-lease)\b|\s-[a-zA-Z]*f\b)"),
     "git push --force. Usa --force-with-lease en tu propia rama si de verdad hace falta, y pide permiso."),
    (re.compile(r"\bgit\s+push\b[^;&|]*(\s|:)(main|master|develop)(\s|$|;|&)"),
     "push directo a main o develop. Sube tu rama y abre un PR hacia develop."),
    # secrets/ se bloquea salvo README.md, generar.sh y .gitkeep (igual que la regla de escritura).
    (re.compile(r"\bgit\s+add\b[^;&|]*(\s-f\b|\s--force\b|\.env(?!\.example)\b"
                r"|secrets/(?!(?:README\.md|generar\.sh|\.gitkeep)(?:\s|$|[\"';&|]))|facial_data)"),
     "git add de secretos o forzado sobre .gitignore."),
    (re.compile(r"\b(cat|less|more|head|tail|bat|base64|xxd|strings|cp|scp)\b[^;&|]*(\.env(?!\.example)\b|\.?secrets/(?!README|generar)|/run/secrets)"),
     "lectura o copia de secretos desde la shell."),
    # `env`/`printenv` solo cuentan como comando (inicio o tras ; & | ( ), no dentro de un patrón de grep.
    (re.compile(r"(?:^|[;&|(])\s*(printenv|env)\s*($|[|;&)])", re.M),
     "volcado de variables de entorno (pueden contener credenciales)."),
    (re.compile(r"(curl|wget)\b[^|]*\|\s*(sudo\s+)?(ba|z)?sh\b"),
     "ejecutar scripts descargados con curl|sh."),
    (re.compile(r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f?\s+(/|~|\$HOME|\.\.?)(\s|$)"),
     "rm recursivo sobre la raíz, el home o el proyecto completo."),
]


# Un PR o un commit puede *mencionar* /run/secrets, .env o develop sin leerlos (#29). Antes de aplicar
# BASH_RULES se enmascara SOLO el valor entre comillas de -m/--message/--body/--title/-b/-t de
# `git commit` y `gh pr|issue create|edit|comment`. Ese valor puede ser un heredoc con delimitador
# entre comillas (`"$(cat <<'FIN' ... FIN)"`: no hay expansión) siempre que tenga la forma estricta:
# la línea de apertura sin nada más, ninguna línea intermedia igual al delimitador y `)` tras el cierre.
# Si el valor tiene otro `$` o una comilla invertida no se enmascara, porque podría ejecutar algo.
# Un heredoc fuera de esos flags (p. ej. `bash -c "$(cat <<'EOF' ... EOF)"`) se analiza entero, y el
# cuerpo de un PR se pasa con `--body-file /tmp/pr<N>-body.md`, que esta regla nunca lee.
_HEREDOC = (r"\$\(\s*cat\s+<<\s*'(\w+)'[ \t]*\n"
            r"(?:(?![ \t]*\@[ \t]*(?:\n|\Z))[^\n]*\n)*\@\n[ \t]*\)")
HEREDOC_CALL = re.compile(_HEREDOC.replace("@", "1"))
MENSAJE_CMD = re.compile(r"\b(?:git\s+commit|gh\s+(?:pr|issue)\s+(?:create|edit|comment))\b")
MENSAJE_FLAG = re.compile(
    r"(\s(?:-[a-zA-Z]*m|--message|--body|--title|-t|-b)(?:=|\s+))"
    r"(?:\"" + _HEREDOC.replace("@", "2") + r"\"|\"(?:[^\"\\$`]|\\.)*\"|'[^']*')")


def _fin_segmento(cmd: str, i: int) -> int:
    """Índice del primer ; & | o salto de línea fuera de comillas, a partir de i."""
    quote = ""
    while i < len(cmd):
        c = cmd[i]
        if quote:
            if c == "$" and quote == '"':
                h = HEREDOC_CALL.match(cmd, i)
                if h:
                    i = h.end()
                    continue
            if c == "\\" and quote == '"':
                i += 1
            elif c == quote:
                quote = ""
        elif c == "\\":
            i += 1
        elif c in "'\"":
            quote = c
        elif c in ";&|\n":
            return i
        i += 1
    return len(cmd)


def enmascarar_mensajes(cmd: str) -> str:
    out, pos = [], 0
    for m in MENSAJE_CMD.finditer(cmd):
        if m.start() < pos:
            continue
        fin = _fin_segmento(cmd, m.end())
        out.append(cmd[pos:m.end()])
        out.append(MENSAJE_FLAG.sub(r'\1""', cmd[m.end():fin]))
        pos = fin
    out.append(cmd[pos:])
    return "".join(out)


PROTECTED_BRANCHES = {"main", "master", "develop"}
WRITE_GIT = re.compile(r"\bgit\s+(commit|merge|cherry-pick|revert|am)\b")


def current_branch() -> str:
    import subprocess
    try:
        return subprocess.run(["git", "-C", PROJECT, "branch", "--show-current"],
                              capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:
        return ""


def check_bash(data: dict) -> None:
    cmd = (data.get("tool_input", {}) or {}).get("command", "") or ""
    texto = enmascarar_mensajes(cmd)
    for rx, why in BASH_RULES:
        if rx.search(texto):
            block(why)
    if WRITE_GIT.search(texto) and current_branch() in PROTECTED_BRANCHES:
        block(f"estás en '{current_branch()}'. No se hacen commits ni merges aquí: "
              "crea un worktree con una rama nueva desde origin/develop y abre un PR.")


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        data = json.load(sys.stdin)
    except Exception:
        return  # entrada inesperada: no bloquear por un fallo del propio hook
    if mode == "files":
        check_files(data)
    elif mode == "bash":
        check_bash(data)


if __name__ == "__main__":
    main()
