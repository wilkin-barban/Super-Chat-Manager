#!/usr/bin/env python3
"""Read-only image history for the application; Redis is never a candidate."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys

PROJECT = REPO = APP = "super-chat-manager"
SERVICES = {APP: APP, "redis": "super-chat-manager-redis"}
SHA = re.compile(r"[0-9a-f]{64}")
FMT = "\t".join((
    "{{.Name}}", "{{.Id}}", "{{.Image}}", "{{.State.Status}}",
    '{{with index .State "Health"}}{{.Status}}{{else}}none{{end}}',
    '{{index .Config.Labels "com.docker.compose.project"}}',
    '{{index .Config.Labels "com.docker.compose.service"}}',
    '{{index .Config.Labels "com.docker.compose.project.config_files"}}',
    '{{index .Config.Labels "com.docker.compose.config-hash"}}',
))


def docker(*args, input_text=None, cwd=None):
    return subprocess.run(["docker", *args], check=True, capture_output=True,
                          text=True, input=input_text, cwd=cwd, timeout=15).stdout.strip()


def snapshot(files, run):
    result = {}
    for service, name in SERVICES.items():
        fields = run("container", "inspect", "--format", FMT, name).split("\t")
        actual, cid, image, state, health, project, owner, active_files, config = fields
        expected = [str(file) for file in files]
        allowed_file_lists = (expected, expected[:1]) if service == "redis" else (expected,)
        if ((actual, state, health, project, owner) !=
                ("/" + name, "running", "healthy", PROJECT, service)
                or active_files.split(",") not in allowed_file_lists
                or not SHA.fullmatch(cid) or not SHA.fullmatch(config)
                or not image.startswith("sha256:") or not SHA.fullmatch(image[7:])):
            raise ValueError(f"No se pudo confirmar identidad o salud de {service}")
        result[service] = {"container_id": cid, "image_id": image, "compose_hash": config}
    return result


def desired(files, run):
    file_args = tuple(arg for file in files for arg in ("--file", str(file)))
    root = files[0].parent
    compose = ("compose", "--project-name", PROJECT, "--project-directory", str(root))
    # Older Compose config --hash skips service env_file resolution (docker/compose#14001).
    # Render first and hash the canonical model via stdin, never printing or saving it.
    # Keep Compose's dollar escaping intact for the second parse.
    resolved = run(*compose, *file_args, "config", "--format", "json", cwd=root)
    out = run(*compose, "--file", "-", "config", "--hash", "*",
              input_text=resolved, cwd=root)
    entries = {}
    for row in out.splitlines():
        service, digest = row.split()
        if service not in SERVICES or service in entries or not SHA.fullmatch(digest):
            raise ValueError("No se pudo comparar la huella de Compose")
        entries[service] = digest
    if entries.keys() != SERVICES.keys():
        raise ValueError("Faltan servicios en la configuración de Compose")
    return entries


def image_tags(run):
    out = run("image", "ls", "--no-trunc", "--filter", f"reference={REPO}:*",
              "--format", "{{.Repository}}\t{{.Tag}}\t{{.ID}}")
    tags = {}
    for row in out.splitlines():
        repo, tag, image = row.split("\t")
        if repo != REPO or tag == "<none>":
            continue
        if (not image.startswith("sha256:") or not SHA.fullmatch(image[7:])
                or (tag in tags and tags[tag] != image)):
            raise ValueError("Inventario de imágenes ambiguo")
        tags[tag] = image
    return tags


def is_retention_tag(tag):
    if not re.fullmatch(r"retention-[0-9]{8}T[0-9]{6}Z", tag):
        return False
    try:
        datetime.strptime(tag[10:], "%Y%m%dT%H%M%SZ")
    except ValueError:
        return False
    return True


def collect(path, keep=3, run=docker, overrides=()):
    files = (path, *overrides)
    active, refs, config = snapshot(files, run), image_tags(run), desired(files, run)
    if active != snapshot(files, run) or refs != image_tags(run) or config != desired(files, run):
        raise ValueError("El estado cambió durante el inventario; vuelve a ejecutar")
    current = active[APP]["image_id"]
    seen, history, aliases = {current}, [], []
    policy = sorted((tag for tag in refs if is_retention_tag(tag)), reverse=True)
    for tag in policy:
        image = refs[tag]
        if image in seen:
            aliases.append(tag)
        else:
            history.append({"tag": tag, "image_id": image})
            seen.add(image)
    drift = [s for s in SERVICES if config[s] != active[s]["compose_hash"]]
    blockers = [f"compose_hash_mismatch:{s}" for s in drift]
    if not history:
        blockers.append("no_distinct_rollback_image")
    return {
        "mode": "report-only", "project": PROJECT, "image_repository": REPO,
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "current": {**active[APP], "health": "healthy",
                    "tags": sorted(t for t, i in refs.items() if i == current)},
        "redis": {"health": "healthy", "compose_matches_running": "redis" not in drift,
                  "retention_managed": False},
        "disk_compose_hashes": config, "automation_blockers": blockers,
        "keep_previous": keep, "previous_observed_images": history[:keep],
        "older_images_for_review_only": history[keep:],
        "duplicate_or_active_policy_tags": aliases,
        "non_policy_tags_preserved": sorted(set(refs) - set(policy)), "deletion_enabled": False,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--compose-file", type=Path, required=True)
    p.add_argument("--compose-override", action="append", type=Path, default=[])
    p.add_argument("--keep", type=int, default=3)
    args = p.parse_args()
    if not 1 <= args.keep <= 50:
        p.error("--keep debe estar entre 1 y 50")
    try:
        extras = tuple(file.resolve(strict=True) for file in args.compose_override)
        report = collect(args.compose_file.resolve(strict=True), args.keep, overrides=extras)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        msg = str(exc) if isinstance(exc, ValueError) else "No se pudo consultar Docker o Compose"
        print("retención: " + msg, file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
