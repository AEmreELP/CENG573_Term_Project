"""Run the verified normal GET flow for each CENG 573 application."""

import argparse
import csv
from datetime import datetime, timezone
from getpass import getpass
from hashlib import sha256
from http.client import HTTPException
import json
import os
from pathlib import Path, PurePosixPath
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from tara import APPS, EXPERIMENT, REPOSITORIES, git
from zap_pasif import passive_report, zap_api


APP_PATHS = {
    "RestAPI": ("/users", "/products", "/tasks"),
    "authantication": ("/login", "/login", "/login"),
    "blogAndContent": ("/", "/", "/"),
    "eCommerce": ("/", "/", "/login"),
    "fileManagement": ("/", "/login", "/login"),
}
SOURCE_SUFFIXES = {".py", ".html", ".css", ".svg", ".txt"}
SMOKE_CHECK = """
from flask.cli import ScriptInfo
import sys

app = ScriptInfo(app_import_path="app").load_app()
with app.test_client() as client:
    response = client.get(sys.argv[1])
    print(f"GET {sys.argv[1]} -> {response.status_code}")
    sys.exit(0 if response.status_code == 200 else 1)
"""


def copy_source(repo, app, destination):
    files = {}
    for name in git(repo, "ls-files", "-z", "--", app).split("\0"):
        path = PurePosixPath(name)
        if path.suffix not in SOURCE_SUFFIXES:
            continue
        source = repo / path
        if not source.is_file() or source.is_symlink() or not source.resolve().is_relative_to(repo):
            raise ValueError(f"Expected a tracked regular file: {source}")
        content = source.read_bytes()
        copy = destination / path.relative_to(app)
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_bytes(content)
        files[name] = sha256(content).hexdigest()
    if not (destination / "app.py").is_file():
        raise ValueError(f"Missing app.py: {repo.name}/{app}")
    return files


def check_port_available(port):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", port))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=lambda value: Path(value).absolute(), required=True,
                        help="Python executable in a prepared Flask virtual environment")
    parser.add_argument("--zap-port", type=int, default=8080)
    parser.add_argument("--first-port", type=int, default=5200)
    parser.add_argument("--output-dir", type=Path, help="Use a new directory at this path for the evidence.")
    parser.add_argument("--kontrol", action="store_true",
                        help="Verify the normal GET with Flask's test client without ZAP")
    args = parser.parse_args()
    count = len(REPOSITORIES) * len(APPS)
    if not args.python.is_file():
        parser.error("The prepared Flask Python executable was not found.")
    if not 1 <= args.zap_port <= 65535 or not 1 <= args.first_port <= 65536 - count:
        parser.error("Ports must be valid and leave room for all applications.")
    if args.first_port <= args.zap_port < args.first_port + count:
        parser.error("The Flask port range must not include the ZAP proxy port.")

    key = ""
    if not args.kontrol:
        key = os.environ.get("ZAP_API_KEY") or getpass("ZAP API key: ")
        if not key:
            parser.error("A ZAP API key is required.")
        try:
            zap_api(args.zap_port, key, "core/view/version")
            zap_api(args.zap_port, key, "reports/view/templates")
        except (OSError, HTTPException, RuntimeError) as error:
            parser.error(str(error))

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    label = "http-kontrol" if args.kontrol else "zap-pasif"
    category = "HTTP-Kontrol" if args.kontrol else "OWASP-ZAP"
    output = (args.output_dir or EXPERIMENT / "sonuclar" / category / f"{stamp}-{label}-toplu").absolute()
    output.mkdir(parents=True)
    with (output / "requirements.lock.txt").open("w") as stream:
        subprocess.run([str(args.python), "-m", "pip", "freeze"], stdout=stream, check=True)
    with (output / "ozet.tsv").open("w", encoding="utf-8", newline="") as stream:
        summary = csv.writer(stream, delimiter="\t")
        summary.writerow(("repo", "app", "path", "port", "status", "detail"))
        failures = 0
        index = 0
        for repo_name in REPOSITORIES:
            repo = EXPERIMENT.parent / repo_name
            commit = git(repo, "rev-parse", "HEAD").strip()
            for app in sorted(APPS):
                group, version = app.split("/")
                path = APP_PATHS[group][int(version[-1]) - 1]
                port = args.first_port + index
                index += 1
                dest = output / repo_name / app
                dest.mkdir(parents=True)
                status, detail = "ok", ""
                try:
                    with TemporaryDirectory(prefix="ceng573-http-") as tmp:
                        copy = Path(tmp)
                        hashes = copy_source(repo, app, copy)
                        (dest / "kaynak.json").write_text(json.dumps(
                            {"commit": commit, "inputs_sha256": hashes}, indent=2,
                        ) + "\n")
                        if args.kontrol:
                            with (dest / "flask.log").open("wb") as log:
                                subprocess.run(
                                    [str(args.python), "-B", "-c", SMOKE_CHECK, path],
                                    cwd=copy, stdout=log, stderr=subprocess.STDOUT,
                                    timeout=30, check=True,
                                )
                        else:
                            check_port_available(port)
                            run = SimpleNamespace(
                                zap_port=args.zap_port, app_port=port, paths=[path],
                                flask_dir=copy, python=args.python,
                            )
                            passive_report(run, dest, key)
                except (OSError, RuntimeError, ValueError, HTTPException, KeyError,
                        subprocess.SubprocessError) as error:
                    failures += 1
                    status, detail = "error", str(error)
                summary.writerow((repo_name, app, path, "" if args.kontrol else port, status, detail))
                stream.flush()
                suffix = f" ({detail})" if detail else ""
                print(f"{index}/{count} {repo_name}/{app} GET {path}: {status}{suffix}", flush=True)
                if index == 1 and status == "error" and not args.kontrol:
                    print(f"İlk ZAP vakası başarısız. Toplu koşu durduruldu. {output}", file=sys.stderr)
                    return 1
    print(f"{count - failures}/{count} başarılı. {output}")
    return int(failures != 0)


if __name__ == "__main__":
    sys.exit(main())
