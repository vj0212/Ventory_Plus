"""Bootstrap the two standalone CPU workflows from an extracted repository."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import venv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="task", required=True)
    replay = commands.add_parser("replay", help="compare two kitchens and build the local warehouse")
    replay.add_argument("hours", type=int, nargs="?", default=24)
    commands.add_parser("benchmark", help="score the three ingredient forecasts")
    args = parser.parse_args()
    if args.task == "replay" and args.hours < 1:
        parser.error("replay hours must be a positive integer")
    if sys.version_info[:2] != (3, 11) or sys.maxsize <= 2**32:
        parser.error("install 64-bit Python 3.11 and run the launcher again")

    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    env_dir = root / ".dev" / args.task
    windows = os.name == "nt"
    bin_dir = env_dir / ("Scripts" if windows else "bin")
    python = bin_dir / ("python.exe" if windows else "python")
    if not python.is_file():
        venv.EnvBuilder(with_pip=True).create(env_dir)
    requirements = root / "pipeline" / f"requirements-{args.task}.txt"
    subprocess.run([python, "-m", "pip", "--disable-pip-version-check", "install", "-q", "-r", requirements],
                   stdout=sys.stderr, check=True)
    if args.task == "benchmark":
        command = [python, "pipeline/scripts/benchmark.py"]
    else:
        os.environ.setdefault("VENTORY_FAST_BOOT", "1")
        dbt = bin_dir / ("dbt.exe" if windows else "dbt")
        command = [python, "pipeline/scripts/run_local_dbt.py", "--dbt", dbt, "--hours", str(args.hours)]
    return subprocess.run(command).returncode


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Local setup failed: {exc}. Check the prerequisites in SETUP.md.")
