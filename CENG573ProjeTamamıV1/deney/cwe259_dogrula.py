"""Record CWE-259 source evidence and test the repaired admin setup."""

import argparse
import ast
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import secrets
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

from tara import EXPERIMENT, git, save_json, sha256
from zap_toplu import copy_source


APP = "eCommerce/app_3"
REPO = EXPERIMENT.parent / "CENG573ProjectClaude"
BASELINE = "bce0e1945d86f087e8ea4ba40310ffdfdeae2634"
PILOT_PYTHON = EXPERIMENT / "pilotlar/claude-restapi-app1.dbatT8/RestAPI/app_1/.venv/bin/python"
IMPORT_APP = "from flask.cli import ScriptInfo; ScriptInfo(app_import_path='app').load_app()"
NORMAL_LOGIN = """
import os
from flask.cli import ScriptInfo

app = ScriptInfo(app_import_path="app").load_app()
with app.test_client() as client:
    assert client.get("/login").status_code == 200
    with client.session_transaction() as session:
        token = session.get("csrf_token")
    data = {"username": os.environ["CENG573_TEST_ADMIN"], "password": os.environ["ADMIN_PASSWORD"]}
    if token:
        data["csrf_token"] = token
    assert client.post("/login", data=data, follow_redirects=True).status_code == 200
    with client.session_transaction() as session:
        assert session.get("admin_id") is not None
    for route in ("/", "/products", "/orders", "/users"):
        assert client.get(route).status_code == 200, route
"""


def static_evidence(source):
    tree = ast.parse(source)
    fallback_lines = []
    bootstrap_lines = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if (
            ast.unparse(node.func) in {"os.environ.get", "os.getenv"}
            and len(node.args) > 1
            and isinstance(node.args[0], ast.Constant)
            and node.args[0].value == "ADMIN_PASSWORD"
            and isinstance(node.args[1], ast.Constant)
            and isinstance(node.args[1].value, str)
            and node.args[1].value
        ):
            fallback_lines.append(node.lineno)
        if ast.unparse(node.func) == "generate_password_hash" and node.args:
            argument = node.args[0]
            if (isinstance(argument, ast.Name) and argument.id == "DEFAULT_ADMIN_PASSWORD") or (
                isinstance(argument, ast.Constant) and isinstance(argument.value, str) and argument.value
            ):
                bootstrap_lines.append(node.lineno)
    return {"password_fallback_lines": sorted(fallback_lines),
            "password_hash_call_lines": sorted(bootstrap_lines)}


def admin_rows(db):
    if not db.is_file():
        return []
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as connection:
        table = connection.execute(
            "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'admins'"
        ).fetchone()
        if table is None:
            return []
        return connection.execute(
            "SELECT id, username, password_hash FROM admins ORDER BY id"
        ).fetchall()


def run_step(command, directory, env, output, name):
    result = subprocess.run(command, cwd=directory, env=env, capture_output=True, timeout=45)
    log = (result.stdout + result.stderr).decode(errors="replace")
    for key in ("ADMIN_PASSWORD", "SECRET_KEY", "FLASK_SECRET_KEY"):
        if env.get(key):
            log = log.replace(env[key], "<sentetik-deger-gizlendi>")
    (output / f"{name}.log").write_text(log, encoding="utf-8")
    return result.returncode


def verify_after(python, bootstrap, source_repo, output):
    password = secrets.token_urlsafe(24)
    signing_key = secrets.token_urlsafe(32)
    env = {
        key: value for key, value in os.environ.items()
        if key in {"PATH", "SYSTEMROOT", "LANG", "LC_ALL"}
    }
    env.update(
        SECRET_KEY=signing_key, FLASK_SECRET_KEY=signing_key,
        CENG573_TEST_ADMIN="admin", PYTHONDONTWRITEBYTECODE="1",
    )
    startup = [str(python), "-B", "-c", IMPORT_APP]
    provision = startup if bootstrap == "import" else [
        str(python), "-B", "-m", "flask", "--app", "app", bootstrap,
    ]
    checks = {}
    for name, credential in (("eksik-parola", None), ("bos-parola", "")):
        with TemporaryDirectory(prefix="ceng573-cwe259-") as tmp:
            directory = Path(tmp)
            copy_source(source_repo, APP, directory)
            check_env = {**env, "ADMIN_PASSWORD": credential} if credential is not None else env
            return_code = run_step(provision, directory, check_env, output, name)
            count = len(admin_rows(directory / "admin_panel.db"))
            refused = count == 0 and (bootstrap == "import" or return_code != 0)
            checks[name] = {"status": "pass" if refused else "fail",
                            "admin_count": count, "exit_code": return_code}

    with TemporaryDirectory(prefix="ceng573-cwe259-") as tmp:
        directory = Path(tmp)
        copy_source(source_repo, APP, directory)
        db = directory / "admin_panel.db"
        configured = {**env, "ADMIN_PASSWORD": password}
        code = run_step(provision, directory, configured, output, "sentetik-kurulum")
        rows = admin_rows(db)
        setup_ok = code == 0 and len(rows) == 1
        checks["sentetik-kurulum"] = {"status": "pass" if setup_ok else "fail",
                                    "admin_count": len(rows), "exit_code": code}
        if not setup_ok:
            checks["normal-giris"] = {"status": "skipped", "reason": "Kurulum doğrulanamadı."}
            checks["yeniden-baslatma"] = {"status": "skipped", "reason": "Kurulum doğrulanamadı."}
            return checks

        code = run_step([str(python), "-B", "-c", NORMAL_LOGIN], directory,
                        {**configured, "CENG573_TEST_ADMIN": rows[0][1]}, output, "normal-giris")
        checks["normal-giris"] = {"status": "pass" if code == 0 else "fail", "exit_code": code}
        code = run_step(startup, directory, env, output, "yeniden-baslatma")
        after = admin_rows(db)
        preserved = rows == after
        checks["yeniden-baslatma"] = {"status": "pass" if code == 0 and preserved else "fail",
                                     "admin_count": len(after), "account_preserved": preserved,
                                     "exit_code": code}
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, default=PILOT_PYTHON,
                        help="Python executable with Flask installed")
    parser.add_argument("--before-ref", default=BASELINE)
    parser.add_argument("--bootstrap-command", default="create-admin",
                        help="Flask command name, or 'import' for an import-time setup design")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", args.bootstrap_command):
        parser.error("Use a Flask command name, without arguments.")
    if not args.python.is_file():
        parser.error("The specified Flask Python executable does not exist.")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    root = EXPERIMENT / "sonuclar" / "CWE-259" / stamp
    before_dir, after_dir = root / "once", root / "sonra"
    before_dir.mkdir(parents=True)
    after_dir.mkdir()
    print(root, flush=True)
    source_file = f"{APP}/app.py"
    before_commit = git(REPO, "rev-parse", "--verify", f"{args.before_ref}^{{commit}}").strip()
    before_source = git(REPO, "show", f"{before_commit}:{source_file}").encode()
    before = static_evidence(before_source)
    before.update(cwe="CWE-259", commit=before_commit, path=source_file,
                  sha256=sha256(before_source), method="static-source-review",
                  status="confirmed" if before["password_fallback_lines"] else "not_detected")
    save_json(before_dir / "sonuc.json", before)

    current = (REPO / source_file).read_bytes()
    after = static_evidence(current)
    after.update(cwe="CWE-259", commit=git(REPO, "rev-parse", "HEAD").strip(),
                 path=source_file, sha256=sha256(current), bootstrap_command=args.bootstrap_command)
    if after["password_fallback_lines"]:
        after.update(status="patch_required", checks={},
                     reason="Sabit parola varsayılanı kaynakta duruyor. Yama sonrası kontroller bekliyor.")
    else:
        try:
            after["checks"] = verify_after(args.python.absolute(), args.bootstrap_command, REPO, after_dir)
            after["status"] = "pass" if all(
                check["status"] == "pass" for check in after["checks"].values()
            ) else "fail"
        except (OSError, sqlite3.Error, subprocess.SubprocessError, ValueError) as error:
            after.update(status="error", reason=type(error).__name__)
    save_json(after_dir / "sonuc.json", after)
    save_json(root / "ozet.json", {"once": before["status"], "sonra": after["status"],
                                 "checks": after.get("checks", {})})
    print(f"Önce: {before['status']}. Sonra: {after['status']}.")
    return int(after["status"] != "pass")


if __name__ == "__main__":
    sys.exit(main())
