"""Send normal local HTTP requests with ZAP and export a passive report."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from getpass import getpass
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.parse import urlencode, urlsplit


def request(port, path, headers=None):
    connection = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("GET", path, headers=headers or {})
        with connection.getresponse() as response:
            return response.status, response.read()
    finally:
        connection.close()


def zap_api(port, key, endpoint, **params):
    query = f"?{urlencode(params)}" if params else ""
    status, body = request(port, f"/JSON/{endpoint}/{query}", {"X-ZAP-API-Key": key})
    try:
        data = json.loads(body)
    except ValueError as error:
        raise RuntimeError(f"ZAP API returned HTTP {status} for {endpoint}") from error
    if status != 200 or "code" in data:
        raise RuntimeError(f"ZAP API {endpoint}: {data.get('code', status)}")
    return data


def normal_get(port, key, site, path):
    host = urlsplit(site).netloc
    message = f"GET {site}{path} HTTP/1.1\r\nHost: {host}\r\nAccept: */*\r\n\r\n"
    result = zap_api(port, key, "core/action/sendRequest", request=message, followRedirects="false")
    response, = result["sendRequest"]
    status = int(response["responseHeader"].splitlines()[0].split()[1])
    if status != 200:
        raise RuntimeError(f"ZAP GET {path} returned HTTP {status}; expected 200.")
    return status


def wait_until_ready(port, path, process):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process and process.poll() is not None:
            raise RuntimeError("Flask stopped during startup. Check flask.log.")
        try:
            status, _ = request(port, path)
            if status != 200:
                raise RuntimeError(f"GET {path} returned HTTP {status}; expected 200.")
            return
        except (OSError, HTTPException):
            time.sleep(0.5)
    raise RuntimeError("Flask did not answer within 30 seconds.")


@contextmanager
def flask_process(directory, port, output, python=None):
    if directory is None:
        yield None
        return

    python = python or directory / ".venv/bin/python"
    env = {key: value for key, value in os.environ.items() if key != "ZAP_API_KEY"}
    with (output / "flask.log").open("wb") as log:
        process = subprocess.Popen(
            [str(python), "-m", "flask", "--app", "app", "--no-debug", "run",
             "--no-reload", "--host", "127.0.0.1", "--port", str(port)],
            cwd=directory, env=env, stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            yield process
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def passive_report(args, output, key):
    site = f"http://127.0.0.1:{args.app_port}"
    version = zap_api(args.zap_port, key, "core/view/version")["version"]
    if zap_api(args.zap_port, key, "pscan/view/scanOnlyInScope")["scanOnlyInScope"] in (True, "true"):
        raise RuntimeError("ZAP is configured to scan only in-scope traffic. Use a dedicated pilot session with normal passive scanning.")
    with flask_process(args.flask_dir, args.app_port, output, getattr(args, "python", None)) as process:
        wait_until_ready(args.app_port, args.paths[0], process)
        observations = []
        for path in args.paths:
            status = normal_get(args.zap_port, key, site, path)
            observations.append({"method": "GET", "path": path, "status": status})

        deadline = time.monotonic() + 60
        while True:
            time.sleep(0.5)
            remaining = zap_api(args.zap_port, key, "pscan/view/recordsToScan")
            if int(remaining["recordsToScan"]) == 0:
                break
            if time.monotonic() >= deadline:
                raise RuntimeError("ZAP passive queue did not empty within 60 seconds.")

        result = zap_api(
            args.zap_port, key, "reports/action/generate",
            title="CENG 573 ZAP Passive HTTP Report", template="traditional-html",
            sites=site, reportFileName="zap-passive.html", reportDir=str(output),
            description="Normal local GET requests. Passive HTTP inspection.", display="false",
        )
        report = output / "zap-passive.html"
        if not report.is_file() or not report.stat().st_size:
            raise RuntimeError("ZAP did not save zap-passive.html in the output directory.")
        metadata = {
            "site": site, "zap_version": version, "requests": observations,
            "transport": "ZAP Core API sendRequest", "records_to_scan": 0, "report": result,
        }
        (output / "zap-run.json").write_text(json.dumps(metadata, indent=2) + "\n")
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Existing pilot directory")
    parser.add_argument("--zap-port", type=int, default=8080)
    parser.add_argument("--app-port", type=int, default=5051)
    parser.add_argument("--path", action="append", dest="paths", required=True)
    parser.add_argument("--flask-dir", type=lambda value: Path(value).resolve(),
                        help="Start and stop Flask from a prepared copy with .venv")
    args = parser.parse_args()
    if args.zap_port == args.app_port or any(
        port < 1 or port > 65535 for port in (args.zap_port, args.app_port)
    ):
        parser.error("Use different valid ports for ZAP and Flask.")
    if any(not path.startswith("/") or path.startswith("//") or urlsplit(path).fragment
           for path in args.paths):
        parser.error("Provide normal HTTP paths such as /users.")
    if not args.output.is_dir():
        parser.error("The pilot directory does not exist.")
    if args.flask_dir and not (args.flask_dir / ".venv/bin/python").is_file():
        parser.error("The Flask copy must contain an installed .venv.")
    if args.flask_dir:
        try:
            request(args.app_port, args.paths[0])
        except ConnectionRefusedError:
            pass
        else:
            parser.error("The Flask port already answers. Stop it or omit --flask-dir.")

    key = os.environ.get("ZAP_API_KEY") or getpass("ZAP API key: ")
    if not key:
        parser.error("A ZAP API key is required for report generation.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = args.output.resolve() / "OWASP-ZAP" / f"zap-{stamp}"
    output.mkdir(parents=True)
    try:
        print(passive_report(args, output, key))
    except (OSError, RuntimeError, ValueError, KeyError, HTTPException) as error:
        print(f"{error}\nOutput: {output}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
