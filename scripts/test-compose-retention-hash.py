"""Check the reporter's resolved hash against actual Compose container metadata."""
import json
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4


def main(image):
    report = runpy.run_path(str(Path(__file__).with_name("report-retention.py")))
    desired = report["desired"]
    app = report["APP"]
    project = f"scm-hash-test-{uuid4().hex[:12]}"
    with TemporaryDirectory(prefix="scm-hash-") as temporary:
        root = Path(temporary)
        base, overlay, environment = (root / name for name in
                                      ("compose.json", "vps.json", "app.env"))
        container = {"image": image, "network_mode": "none"}
        base.write_text(json.dumps({"services": {
            app: {**container, "env_file": ["app.env"], "command": ["echo", "$$literal"]},
            "redis": container,
        }}))

        def set_memory(limit):
            overlay.write_text(json.dumps({"services": {app: {"mem_limit": limit}}}))

        synthetic = "SCM_RETENTION_TEST='ficticio$lower $$literal'\n"
        environment.write_text(synthetic)
        set_memory("512m")

        def run(*args, **kwargs):
            if args[:3] == ("compose", "--project-name", app):
                args = (*args[:2], project, *args[3:])
            return report["docker"](*args, **kwargs)

        files = (base, overlay)
        compose = ("compose", "--project-name", project, "--project-directory",
                   str(root), "-f", str(base), "-f", str(overlay))

        try:
            run(*compose, "create", "--no-build", "--pull", "never", cwd=root)
            labels = {}
            for service in (app, "redis"):
                cid = run(*compose, "ps", "-a", "-q", service, cwd=root)
                labels[service] = run(
                    "container", "inspect", "--format",
                    '{{index .Config.Labels "com.docker.compose.config-hash"}}', cid)
            assert desired(files, run) == labels, "resolved hashes differ from actual labels"

            environment.write_text(synthetic.replace("ficticio", "modificado"))
            env_drift = desired(files, run)
            assert env_drift[app] != labels[app] and env_drift["redis"] == labels["redis"]

            environment.write_text(synthetic)
            set_memory("256m")
            mem_drift = desired(files, run)
            assert mem_drift[app] != labels[app] and mem_drift["redis"] == labels["redis"]

            set_memory("512m")
            assert desired(files, run) == labels
            print("Compose: hashes match labels; changed env_file and RAM both detected")
        finally:
            run(*compose, "rm", "--force", cwd=root)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: test-compose-retention-hash.py LOCAL_IMAGE")
    try:
        main(sys.argv[1])
    except subprocess.CalledProcessError as exc:
        raise SystemExit(f"Docker command failed (exit {exc.returncode})") from None
