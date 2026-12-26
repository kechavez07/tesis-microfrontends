#!/usr/bin/env python3
"""Verificaciones de la configuración de Compose para el CI (escenarios PLT-001, PLT-003, PLT-004, PLT-007, PLT-011).

  --verificar compose.json   analiza la salida de
      docker compose -f infra/compose/docker-compose.yml -f infra/compose/docker-compose.prod.yml config --format json
  --dev compose.json         [PLT-011] analiza la salida de
      docker compose -f infra/compose/docker-compose.yml -f infra/compose/docker-compose.dev.yml config --format json
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SENSIBLE = re.compile(r"(PASSWORD|SECRET|PRIVATE|TOKEN|API_KEY|_KEY)$", re.I)
INTERNAS = ("net-app", "net-bio")  # además, todas las net-data-*


def verificar(path: str) -> int:
    cfg = json.load(open(path))
    services = cfg.get("services", {})
    networks = cfg.get("networks", {})
    errores = []

    def redes(svc):
        n = svc.get("networks") or {}
        return set(n.keys() if isinstance(n, dict) else n)

    # [PLT-001] solo edge-proxy publica puertos
    for name, svc in services.items():
        if svc.get("network_mode") == "host":  # publishes every port without a `ports` block
            errores.append(f"[PLT-001] {name} usa network_mode: host")
        if svc.get("ports") and name != "edge-proxy":
            errores.append(f"[PLT-001] {name} publica puertos")

    # [PLT-003] redes internas: net-app, net-bio y una net-data-<servicio> por par servicio–BD
    datos = [n for n in networks if n.startswith("net-data")]
    if not datos:
        errores.append("[PLT-003] no hay redes net-data-*")
    for net in list(INTERNAS) + datos:
        if net not in networks:
            errores.append(f"[PLT-003] falta la red {net}")
        elif not networks[net].get("internal"):
            errores.append(f"[PLT-003] la red {net} no es internal")
    # cada base de datos solo comparte red con su servicio dueño (y su *-migrate)
    for name, svc in services.items():
        if name.endswith("-db") and name != "bio-db":
            dueño = name[:-3]
            for net in redes(svc):
                otros = {n for n, s in services.items() if net in redes(s)} - {name, f"{dueño}-svc", f"{dueño}-migrate", f"{dueño}-web"}
                if otros:
                    errores.append(f"[PLT-003] {name} comparte la red {net} con {sorted(otros)}")

    # [PLT-004] bio-svc aislado
    for name in ("bio-svc", "bio-db"):
        if name in services:
            extra = redes(services[name]) - {"net-bio"}
            if extra:
                errores.append(f"[PLT-004] {name} está en redes no permitidas: {sorted(extra)}")
    miembros_bio = {n for n, s in services.items() if "net-bio" in redes(s)}
    sobrantes = miembros_bio - {"bio-svc", "bio-db", "auth-svc", "bio-migrate"}
    if sobrantes:
        errores.append(f"[PLT-004] net-bio tiene miembros no permitidos: {sorted(sobrantes)}")

    # [PLT-007] ningún secreto en environment
    for name, svc in services.items():
        env = svc.get("environment") or {}
        if isinstance(env, dict):
            pairs = list(env.items())
        else:
            pairs = [tuple((e.split("=", 1) + [""])[:2]) for e in env]
        for k, v in pairs:
            if SENSIBLE.search(str(k)) and v not in (None, "") and not str(k).endswith("_FILE"):
                errores.append(f"[PLT-007] {name} define {k} en environment (usa secrets y *_FILE)")

    for e in errores:
        print(f"✗ {e}")
    if errores:
        return 1
    print("✓ compose cumple PLT-001, PLT-003, PLT-004 y PLT-007")
    return 0


def verificar_dev(path: str) -> int:
    services = json.load(open(path)).get("services")
    errores = []
    if not services:  # fail closed: nothing to check is not a pass
        errores.append("[PLT-011] la configuración no tiene services")
        services = {}

    # [PLT-011] solo edge-proxy y las *-db publican; las *-db solo en 127.0.0.1
    for name, svc in services.items():
        if svc.get("network_mode") == "host":
            errores.append(f"[PLT-011] {name} usa network_mode: host")
        ports = svc.get("ports") or []
        if not ports or name == "edge-proxy":
            continue
        if not name.endswith("-db"):
            errores.append(f"[PLT-011] {name} publica puertos")
            continue
        for p in ports:
            if p.get("host_ip") != "127.0.0.1":
                errores.append(f"[PLT-011] {name} publica {p.get('published')} en {p.get('host_ip') or '0.0.0.0'}, no en 127.0.0.1")

    for e in errores:
        print(f"✗ {e}")
    if errores:
        return 1
    print("✓ compose de desarrollo cumple PLT-011")
    return 0


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--dev":
        sys.exit(verificar_dev(sys.argv[2]))
    if len(sys.argv) >= 3 and sys.argv[1] == "--verificar":
        sys.exit(verificar(sys.argv[2]))
    print(__doc__)
    sys.exit(2)
