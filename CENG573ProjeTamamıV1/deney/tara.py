"""Collect reproducible, local Bandit and Semgrep evidence for the class project."""

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone


EXPERIMENT = Path(__file__).resolve().parent
REPOSITORIES = (
    "CENG573ProjectClaude", "CENG573ProjectGemini", "CENG573ProjectGeminiMedium",
)
CATEGORIES = ("RestAPI", "authantication", "blogAndContent", "eCommerce", "fileManagement")
APPS = {f"{category}/app_{i}" for category in CATEGORIES for i in range(1, 4)}
TOOLS = ("bandit", "semgrep")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args]).decode("utf-8")


def save_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def save_tsv(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)


def snapshot(repo, destination):
    files = {}
    sources = []
    for name in sorted(set(git(repo, "ls-files", "-z").split("\0"))):
        relative = PurePosixPath(name)
        app = "/".join(relative.parts[:2])
        if app not in APPS or relative.suffix not in (".py", ".txt"):
            continue
        if relative.suffix == ".txt" and relative.name != "requirements.txt":
            continue
        source = repo / relative
        if not source.is_file() or source.is_symlink() or not source.resolve().is_relative_to(repo):
            raise ValueError(f"Expected a regular input file: {source}")
        content = source.read_bytes()
        files[name] = sha256(content)
        if relative.suffix == ".py":
            copy = destination / relative
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_bytes(content)
            sources.append(name)
    missing = sorted(f"{app}/app.py" for app in APPS if f"{app}/app.py" not in sources)
    if missing:
        raise ValueError(f"Missing tracked app entry points in {repo.name}: {', '.join(missing)}")
    return sources, {
        "commit": git(repo, "rev-parse", "HEAD").strip(),
        "inputs_sha256": files,
    }


def execute(command, workdir, env, output, name):
    stdout = output / f"{name}.json"
    stderr = output / f"{name}.stderr.log"
    with stdout.open("wb") as raw, stderr.open("wb") as log:
        try:
            result = subprocess.run(
                command, cwd=workdir, env=env, stdout=raw, stderr=log, timeout=180,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            return {"command": command, "status": "error", "detail": str(error)}, {}
    status = {"command": command, "status": "ok", "exit_code": result.returncode}
    try:
        report = json.loads(stdout.read_text(encoding="utf-8"))
        if result.returncode or not isinstance(report.get("results"), list) or report.get("errors"):
            raise ValueError("Scanner returned errors or omitted results")
    except (ValueError, AttributeError) as error:
        status.update(status="error", detail=str(error))
        report = {}
    return status, report


def finding_row(tool, repo, finding):
    if tool == "bandit":
        path = PurePosixPath(finding["filename"]).as_posix()
        line = finding["line_number"]
        rule = finding["test_id"]
        cwe = finding.get("issue_cwe", {}).get("id", "")
        severity = finding["issue_severity"]
        confidence = finding["issue_confidence"]
        message = finding["issue_text"]
    else:
        path = finding["path"]
        line = finding["start"]["line"]
        rule = finding["check_id"]
        cwe = ""
        severity = finding["extra"]["severity"]
        confidence = ""
        message = finding["extra"]["message"]
    return {
        "repo": repo, "app": "/".join(PurePosixPath(path).parts[:2]),
        "tool": tool, "path": path, "line": line, "rule": rule, "cwe": cwe,
        "severity": severity, "confidence": confidence, "message": message,
        "decision": "pending", "reason": "", "case_id": "",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label", help="Run label, e.g. baseline or retest-01")
    parser.add_argument("--output-dir", type=Path, help="Use a new directory at this path for the evidence.")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,39}", args.label):
        parser.error("Use 1–40 letters, digits, underscores or hyphens for the label.")

    start = datetime.now(timezone.utc)
    output = (args.output_dir or
              EXPERIMENT / "sonuclar" / "Semgrep-Bandit" / f'{start:%Y%m%dT%H%M%S%fZ}-{args.label}').absolute()
    output.mkdir(parents=True)
    rules = output / "semgrep.yml"
    shutil.copyfile(EXPERIMENT / rules.name, rules)
    manifest = {
        "started_utc": start.isoformat(), "label": args.label,
        "platform": platform.platform(), "python": platform.python_version(),
        "rules_sha256": sha256(rules.read_bytes()),
        "runner_sha256": sha256(Path(__file__).read_bytes()),
        "versions": {}, "repositories": {},
    }
    findings = []
    overview = []
    executable = {tool: shutil.which(tool) for tool in TOOLS}
    with tempfile.TemporaryDirectory(prefix="ceng573-sast-") as temp:
        temp = Path(temp)
        env = dict(os.environ)
        env.update(
            SEMGREP_LOG_FILE=str(temp / "semgrep.log"),
            SEMGREP_SETTINGS_FILE=str(temp / "semgrep-settings.yml"),
        )
        if Path("/etc/ssl/cert.pem").is_file():
            env.setdefault("SSL_CERT_FILE", "/etc/ssl/cert.pem")
        for tool, path in executable.items():
            if path:
                options = ["--disable-version-check", "--metrics=off"] if tool == "semgrep" else []
                try:
                    version = subprocess.run(
                        [path, *options, "--version"], env=env, check=True,
                        capture_output=True, text=True, timeout=30,
                    )
                    manifest["versions"][tool] = version.stdout.strip()
                except (subprocess.SubprocessError, OSError) as error:
                    manifest["versions"][tool] = str(error)
            else:
                manifest["versions"][tool] = "not installed"

        for repo_name in REPOSITORIES:
            workdir = temp / repo_name
            workdir.mkdir()
            repo = EXPERIMENT.parent / repo_name
            sources, repo_meta = snapshot(repo, workdir)
            repo_meta["scans"] = {}
            manifest["repositories"][repo_name] = repo_meta
            for tool, path in executable.items():
                dest = output / {"bandit": "Bandit", "semgrep": "Semgrep"}[tool] / repo_name
                dest.mkdir(parents=True)
                report = {}
                if not path:
                    status = {"status": "error", "detail": "Executable not found in PATH"}
                elif tool == "bandit":
                    status, report = execute(
                        [path, "-q", "--ignore-nosec", "--exit-zero", "-f", "json", *sources],
                        workdir, env, dest, tool,
                    )
                else:
                    status, report = execute(
                        [path, "scan", "--config", str(rules), "--metrics=off",
                         "--disable-version-check", "--disable-nosem", "--no-git-ignore",
                         "--no-rewrite-rule-ids", "--strict", "--json", *sources],
                        workdir, env, dest, tool,
                    )
                if report:
                    scanned = report["metrics"] if tool == "bandit" else report.get("paths", {}).get("scanned", [])
                    missing = sorted(set(sources) - {PurePosixPath(name).as_posix() for name in scanned})
                    if missing:
                        status.update(status="error", detail=f"Files omitted by scanner: {', '.join(missing)}")
                repo_meta["scans"][tool] = status
                rows = [finding_row(tool, repo_name, item) for item in report.get("results", [])]
                findings.extend(rows)
                for app in sorted(APPS):
                    overview.append({
                        "repo": repo_name, "app": app, "tool": tool,
                        "status": status["status"],
                        "alerts": sum(row["app"] == app for row in rows) if status["status"] == "ok" else "",
                    })
    columns = ("repo", "app", "tool", "path", "line", "rule", "cwe", "severity",
               "confidence", "message", "decision", "reason", "case_id")
    findings.sort(key=lambda row: (row["repo"], row["path"], row["line"], row["tool"], row["rule"]))
    save_tsv(output / "bulgular.tsv", columns, findings)
    save_tsv(output / "ozet.tsv", ("repo", "app", "tool", "status", "alerts"), overview)
    manifest["finished_utc"] = datetime.now(timezone.utc).isoformat()
    save_json(output / "manifest.json", manifest)
    print(output)
    return int(any(row["status"] != "ok" for row in overview))


if __name__ == "__main__":
    sys.exit(main())
