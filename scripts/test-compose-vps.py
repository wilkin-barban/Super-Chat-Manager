#!/usr/bin/env python3
"""Verify the VPS override changes only the application's memory limit."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BASE = "docker-compose.yml"
VPS = "docker-compose.vps.yml"
APP = "super-chat-manager"
BASE_BYTES = 256 * 1024 * 1024
VPS_BYTES = 512 * 1024 * 1024


def render(root, *files):
    config_files = [arg for file in files for arg in ("-f", file)]
    command = ["docker", "compose", "--project-name", "scm-vps-check",
               "--env-file", ".env", *config_files, "config", "--format", "json"]
    # No credentials or Compose settings from the operator's shell or home.
    env = {"PATH": os.environ.get("PATH", os.defpath), "HOME": str(root)}
    result = subprocess.run(command, cwd=root, env=env, capture_output=True,
                            check=True, text=True, timeout=30)
    return json.loads(result.stdout)


def limits(model):
    return model["services"][APP]["deploy"]["resources"]["limits"]


def verify(base, vps):
    if int(limits(base)["memory"]) != BASE_BYTES:
        raise SystemExit("El archivo base debe mantener 256 MiB")
    if int(limits(vps)["memory"]) != VPS_BYTES:
        raise SystemExit("El override del VPS debe entregar 512 MiB a la app")
    limits(base)["memory"] = limits(vps)["memory"]
    if base != vps:
        raise SystemExit("El override del VPS modifica algo más que la RAM de la app")


def main():
    with tempfile.TemporaryDirectory(prefix="scm-vps-check-") as tmp:
        root = Path(tmp)
        for name in (BASE, VPS):
            shutil.copyfile(ROOT / name, root / name)
        (root / ".env").write_text("PORT=3010\nREDIS_URL=redis://redis:6379\n", encoding="utf-8")
        verify(render(root, BASE), render(root, BASE, VPS))
    print("Compose OK: base 256 MiB, VPS 512 MiB, Redis y demás opciones iguales")


if __name__ == "__main__":
    main()
