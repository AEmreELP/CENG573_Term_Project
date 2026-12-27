"""Build the pinned Atheris environment and run the local validation pilot."""

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys


EXPERIMENT = Path(__file__).resolve().parent
REPO = "CENG573ProjectClaude"
APP = "RestAPI/app_1"
IMAGE = "ceng573-atheris:3.1.0"
PLATFORM = "linux/amd64"
RUNS = 10_000
SEED = 573
MAX_LENGTH = 256
SAMPLES = {
    "gecerli": {"username": "deneme_01", "email": "Test@Example.test"},
    "kismi": {"username": "deneme_01"},
    "bos": {},
    "yanlis_tur": {"username": 7, "email": None},
    "kisa_sinir": {"username": "ab", "email": "test@example.test"},
    "uzun_sinir": {"username": "a" * 30, "email": "test@example.test"},
}


def main():
    repo = EXPERIMENT.parent / REPO
    image_source = EXPERIMENT / "atheris"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = EXPERIMENT / "sonuclar" / "Atheris" / f"{stamp}-pilot" / REPO / APP
    output.mkdir(parents=True)
    print(output, flush=True)

    for directory in ("baslangic-girdileri", "corpus", "artifacts"):
        (output / directory).mkdir()
    for name, record in SAMPLES.items():
        contents = json.dumps(record).encode()
        for directory in ("baslangic-girdileri", "corpus"):
            (output / directory / f"{name}.json").write_bytes(contents)
    shutil.copyfile(repo / APP / "app.py", output / "hedef.py")
    shutil.copyfile(image_source / "harness.py", output / "harness.py")

    build = ["docker", "build", "--platform", PLATFORM, "-t", IMAGE, str(image_source)]
    meta = {
        "repo": REPO, "app": APP, "function": "validate",
        "commit": subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip(),
        "source_sha256": sha256((output / "hedef.py").read_bytes()).hexdigest(),
        "harness_sha256": sha256((output / "harness.py").read_bytes()).hexdigest(),
        "platform": PLATFORM, "atheris_version": "3.1.0", "requested_runs": RUNS,
        "seed": SEED, "max_length": MAX_LENGTH, "build_command": build,
    }
    try:
        with (output / "docker-build.log").open("wb") as log:
            subprocess.run(build, stdout=log, stderr=subprocess.STDOUT, check=True)
        image_id = subprocess.check_output(
            ["docker", "image", "inspect", IMAGE, "--format", "{{.Id}}"], text=True,
        ).strip()
        command = [
            "docker", "run", "--rm", "--platform", PLATFORM, "--network", "none",
            "--mount", f"type=bind,source={output},target=/experiment",
            "--workdir", "/experiment", image_id, "python", "-B", "harness.py", "corpus",
            f"-atheris_runs={RUNS}", f"-seed={SEED}", f"-max_len={MAX_LENGTH}",
            "-artifact_prefix=artifacts/",
        ]
        meta.update(image_id=image_id, run_command=command)
        with (output / "atheris.log").open("wb") as log:
            result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
        meta["exit_code"] = result.returncode
        meta["status"] = "ok" if result.returncode == 0 else "error"
        return result.returncode
    except (OSError, subprocess.CalledProcessError) as error:
        meta.update(status="error", detail=str(error))
        return 1
    finally:
        (output / "manifest.json").write_text(json.dumps(meta, indent=2) + "\n")


if __name__ == "__main__":
    sys.exit(main())
