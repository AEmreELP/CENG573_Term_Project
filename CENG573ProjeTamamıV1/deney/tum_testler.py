"""Run and collect the local static, passive HTTP, and Atheris checks."""

import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import secrets
import shlex
import subprocess
import sys

from cwe259_dogrula import PILOT_PYTHON
from tara import EXPERIMENT, REPOSITORIES, git, save_json


def steps(flask_python, zap_port, root, phase):
    def command(script, *args):
        return [sys.executable, "-B", str(EXPERIMENT / script), *args]

    return [
        ("Semgrep-Bandit", command("tara.py", phase, "--output-dir", str(root / "Semgrep-Bandit"))),
        ("OWASP-ZAP", command("zap_toplu.py", "--python", str(flask_python), "--zap-port",
                             str(zap_port), "--output-dir", str(root / "OWASP-ZAP"))),
        ("Atheris", command("atheris_toplu.py", "--output-dir", str(root / "Atheris"))),
        ("Atheris-Ek", command("atheris_toplu.py", "--form-ek", "--output-dir", str(root / "Atheris-Ek"))),
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("once", "sonra"))
    parser.add_argument("--python", type=Path, default=PILOT_PYTHON,
                        help="Python executable with Flask installed")
    parser.add_argument("--zap-port", type=int, default=8080)
    parser.add_argument("--plan", action="store_true", help="Print the commands without running them.")
    args = parser.parse_args()
    if not args.plan and not args.python.is_file():
        parser.error("The supplied Flask Python executable does not exist.")
    if not 1 <= args.zap_port <= 65535:
        parser.error("The ZAP proxy port is invalid.")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    root = EXPERIMENT / "sonuclar" / "Tum-Testler" / args.phase / stamp
    commands = steps(args.python.absolute(), args.zap_port, root, args.phase)
    if args.plan:
        for label, command in commands:
            print(f"{label}: {shlex.join(command)}")
        return 0

    root.mkdir(parents=True)
    print(root, flush=True)
    manifest = {
        "phase": args.phase, "started_utc": stamp, "zap_mode": "passive",
        "runtime_config": "synthetic-admin-password-and-session-secret",
        "repos": {repo: git(EXPERIMENT.parent / repo, "rev-parse", "HEAD").strip()
                  for repo in REPOSITORIES},
        "steps": [],
    }
    signing_key = secrets.token_urlsafe(32)
    runtime_env = dict(os.environ)
    runtime_env.update(ADMIN_PASSWORD=secrets.token_urlsafe(24),
                       SECRET_KEY=signing_key, FLASK_SECRET_KEY=signing_key)
    for label, command in commands:
        print()
        print(label, flush=True)
        env = runtime_env if label == "OWASP-ZAP" else None
        try:
            code = subprocess.run(command, cwd=EXPERIMENT.parent, env=env).returncode
            step = {"tool": label, "status": "pass" if code == 0 else "error",
                    "exit_code": code, "folder": label}
        except OSError as error:
            step = {"tool": label, "status": "error", "detail": str(error), "folder": label}
        manifest["steps"].append(step)
        save_json(root / "kosu.json", manifest)
    manifest["finished_utc"] = datetime.now(timezone.utc).isoformat()
    save_json(root / "kosu.json", manifest)
    print(root, flush=True)
    return int(any(step["status"] != "pass" for step in manifest["steps"]))


if __name__ == "__main__":
    sys.exit(main())
