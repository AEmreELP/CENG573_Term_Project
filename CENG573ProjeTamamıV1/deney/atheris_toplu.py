"""Run the local Atheris experiment for each reviewed application target."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from atheris_hedefler import TARGETS
from atheris_kos import EXPERIMENT, IMAGE, MAX_LENGTH, PLATFORM, RUNS, SEED
from tara import APPS, REPOSITORIES, git, save_json, save_tsv


BASE_RECORDS = {
    "RestAPI": (
        {"username": "deneme_01", "email": "Test@Example.test", "full_name": "Test Kişisi"},
        {"name": "Test ürünü", "description": "Örnek açıklama", "price": 12.5, "stock_quantity": 20},
        {"title": "Test görevi", "description": "Örnek açıklama", "status": "pending"},
    ),
    "authantication": ({
        "username": "deneme_01", "email": "Test@Example.test",
        "password": "Deneme123!", "confirm": "Deneme123!", "role": "user",
    },) * 3,
    "blogAndContent": ({"title": "Deneme Başlığı", "content": "Örnek yazı."},) * 3,
    "eCommerce": (
        {"title": "Örnek ürün", "size": 1200},
        {"customer_name": "Test Kişisi", "customer_email": "Test@Example.test",
         "shipping_address": "Örnek Cadde 1", "payment_method": "Cash on Delivery (Demo)", "size": 1200},
        {"name": "Örnek ürün", "description": "Deneme", "category": "Test",
         "price": "12.50", "stock": "20", "stock_quantity": "20", "size": 1200},
    ),
    "fileManagement": ({"size": 2048},) * 3,
}

FORM_REPO = "CENG573ProjectClaude"
FORM_TARGETS = {
    "authantication/app_1": ("register: validation", "registration-form", "registration", ("USERNAME_RE", "EMAIL_RE")),
    "authantication/app_2": ("register: validation", "registration-form", "registration", ("USERNAME_RE", "EMAIL_RE")),
    "blogAndContent/app_1": ("read_post_form", "post-form", "post-form", ("TITLE_MAX", "CONTENT_MAX")),
    "blogAndContent/app_2": ("read_comment_form", "comment-form", "comment-form", ("COMMENT_MAX",)),
}


def seed_files(output, sample, profile):
    examples = {
        "normal": sample,
        "empty": {},
        "partial": dict([next(iter(sample.items()))]),
        "short": {key: "a" for key in sample},
        "wrong_type": {key: None for key in sample},
        "boundary": {**sample, "size": 1024},
    }
    if profile == "registration-form":
        examples.update(
            normal={**sample, "confirm_password": sample["password"]},
            short_password={**sample, "password": "abc", "confirm_password": "abc"},
            distinct_passwords={**sample, "confirm_password": "Another123"},
        )
    if profile in {"post-form", "comment-form"}:
        limit = 5000 if profile == "post-form" else 1000
        examples.update(
            content_at_limit={**sample, "content_length": limit},
            content_over_limit={**sample, "content_length": limit + 1},
        )
    if profile == "post-form":
        examples.update(title_at_limit={**sample, "title_length": 150},
                        title_over_limit={**sample, "title_length": 151})
    for directory in ("seeds", "corpus", "artifacts"):
        (output / directory).mkdir()
    for name, example in examples.items():
        for directory in ("seeds", "corpus"):
            save_json(output / directory / f"{name}.json", example)


def run_case(root, image_id, repo_name, app, form_supplement):
    output = root / repo_name / app
    output.mkdir(parents=True)
    spec = FORM_TARGETS[app] if form_supplement else TARGETS[repo_name].get(app)
    meta = {
        "repo": repo_name, "app": app, "function": "", "runs": "", "coverage": "",
        "status": "skipped", "detail": "No reviewed framework-independent target for this app.",
    }
    if not spec:
        save_json(output / "manifest.json", meta)
        return meta

    function, profile, contract, dependencies = spec
    repo = EXPERIMENT.parent / repo_name
    source = repo / app / "app.py"
    group, application = app.split("/")
    sample = BASE_RECORDS[group][int(application[-1]) - 1]
    meta.update(function=function, status="error", detail="")
    try:
        seed_files(output, sample, profile)
        shutil.copyfile(source, output / "hedef.py")
        harness = "form_harness.py" if form_supplement else "toplu_harness.py"
        shutil.copyfile(EXPERIMENT / "atheris" / harness, output / "harness.py")
        save_json(output / "hedef.json", {
            "function": function, "profile": profile, "contract": contract,
            "dependencies": dependencies, "sample": sample,
        })
        command = [
            "docker", "run", "--rm", "--platform", PLATFORM, "--network", "none",
            "--mount", f"type=bind,source={output},target=/experiment",
            "--workdir", "/experiment", image_id, "python", "-B", "harness.py", "corpus",
            f"-atheris_runs={RUNS}", f"-seed={SEED}", f"-max_len={MAX_LENGTH}",
            "-artifact_prefix=artifacts/",
        ]
        meta.update(
            commit=git(repo, "rev-parse", "HEAD").strip(),
            source_sha256=sha256((output / "hedef.py").read_bytes()).hexdigest(),
            harness_sha256=sha256((output / "harness.py").read_bytes()).hexdigest(),
            seed=SEED, requested_runs=RUNS, max_length=MAX_LENGTH, command=command,
            method="flask-request-context" if form_supplement else "pure-python",
        )
        log = output / "atheris.log"
        with log.open("wb") as stream:
            result = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, timeout=90)
        content = log.read_text(errors="replace")
        completed = re.findall(r"(?m)^Done (\d+)(?: runs)? in ", content)
        coverage = re.findall(r"\bcov:\s*(\d+)", content)
        meta.update(runs=int(completed[-1]) if completed else "",
                    coverage=int(coverage[-1]) if coverage else "", exit_code=result.returncode)
        if result.returncode == 0 and meta["runs"] == RUNS and coverage:
            meta["status"] = "ok"
        else:
            meta["detail"] = "See atheris.log for the exit or coverage details."
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        meta["detail"] = str(error)
    save_json(output / "manifest.json", meta)
    return meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--form-ek", action="store_true", help="Run the four Flask form validation targets.")
    parser.add_argument("--output-dir", type=Path, help="Use a new directory at this path for the evidence.")
    args = parser.parse_args()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    label = "form-ek" if args.form_ek else "toplu"
    root = (args.output_dir or EXPERIMENT / "sonuclar" / "Atheris" / f"{stamp}-{label}").absolute()
    root.mkdir(parents=True)
    print(root, flush=True)
    context = EXPERIMENT / "atheris"
    image_tag = "ceng573-atheris-form:3.1.0" if args.form_ek else IMAGE
    dockerfile = context / ("Dockerfile.form" if args.form_ek else "Dockerfile")
    build = ["docker", "build", "--platform", PLATFORM, "-f", str(dockerfile), "-t", image_tag, str(context)]
    try:
        with (root / "docker-build.log").open("wb") as log:
            subprocess.run(build, stdout=log, stderr=subprocess.STDOUT, check=True)
        image = subprocess.check_output(
            ["docker", "image", "inspect", image_tag, "--format", "{{.Id}}"], text=True,
        ).strip()
    except (OSError, subprocess.SubprocessError) as error:
        print(f"{error}. See {root / 'docker-build.log'}", file=sys.stderr)
        return 1
    save_json(root / "manifest.json", {
        "platform": PLATFORM, "atheris_version": "3.1.0", "image_id": image,
        "seed": SEED, "requested_runs_per_app": RUNS, "max_length": MAX_LENGTH,
        "method": "flask-request-context" if args.form_ek else "pure-python",
    })

    fields = ("repo", "app", "function", "status", "runs", "coverage", "detail")
    jobs = ([(FORM_REPO, app) for app in FORM_TARGETS] if args.form_ek else
            [(repo, app) for repo in REPOSITORIES for app in sorted(APPS)])
    rows = []
    with ThreadPoolExecutor(max_workers=3) as workers:
        for row in workers.map(lambda job: run_case(root, image, *job, args.form_ek), jobs):
            rows.append({key: row[key] for key in fields})
            save_tsv(root / "ozet.tsv", fields, rows)
            print(f'{len(rows)}/{len(jobs)} {row["repo"]}/{row["app"]}: {row["status"]}', flush=True)
    return int(any(row["status"] == "error" for row in rows))


if __name__ == "__main__":
    sys.exit(main())
