"""Record the candidate and cohort before the first held-out Ask request."""

import argparse
from datetime import UTC, datetime
import hashlib
from importlib import metadata
import json
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[3]
WORKTREE = ROOT / "build/unified-ask"
HARNESS = Path(__file__).resolve().parent
CONTRACT_FILES = [
    "docs/ASK_STEPS_1_4_HOLDOUT_SPEC.md",
    "build/scope-210/with_pinned_reviewer.py",
    "build/recognition-budget-208-live/contract.json",
    "build/semantic-197-152/artifacts/phase06/annual_lookup_measurement.py",
    "build/semantic-197-152/artifacts/phase06/extraction_pilot_model.py",
    "build/semantic-197-152/artifacts/phase06/live_revenue_lookup.py",
    "build/semantic-197-152/artifacts/phase06/revenue_selection_acceptance.py",
    "build/semantic-197-152/artifacts/phase06/revenue_selection_model.py",
    "build/semantic-197-152/artifacts/phase06/whole_filing_measurement.py",
    "build/semantic-197-152/artifacts/phase06/qwen3-4b-comparison/q4-k-m-run.json.gz",
]


def digest(path: Path) -> str:
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def fingerprint(directory: Path) -> dict[str, str]:
    return {
        path.relative_to(directory).as_posix(): digest(path)
        for path in sorted(directory.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_directory", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    run_directory = args.run_directory.resolve()
    record = run_directory / "freeze.json"
    candidate = run_directory / "candidate"
    data = {
        "candidate": fingerprint(candidate),
        "runner_inputs": fingerprint(run_directory / "runner"),
        "scorer_inputs": fingerprint(run_directory / "scorer"),
        "harness": {path.name: digest(path) for path in sorted(HARNESS.glob("*.py"))},
        "contract": {name: digest(ROOT / name) for name in CONTRACT_FILES},
    }
    if args.verify:
        frozen = json.loads(record.read_text(encoding="utf-8"))
        for section, current in data.items():
            if frozen[section] != current:
                parser.exit(1, f"Frozen inputs changed in {section}.\n")
        print("Frozen candidate, cohort, and harness hashes verified.")
        return

    if record.exists() or candidate.exists():
        parser.exit(1, "A freeze already exists. Preserve it and choose a fresh run directory.\n")
    for section in ("runner_inputs", "scorer_inputs"):
        if not data[section]:
            parser.exit(1, f"Nothing to freeze in {section}.\n")
    shutil.copytree(WORKTREE / "src", candidate / "src", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(WORKTREE / "uv.lock", candidate)
    shutil.copy2(WORKTREE / "pyproject.toml", candidate)
    data["candidate"] = fingerprint(candidate)
    data["candidate_git_head"] = subprocess.check_output(
        ["git", "-C", str(WORKTREE), "rev-parse", "HEAD"], text=True
    ).strip()
    data["frozen_utc"] = datetime.now(UTC).isoformat()
    data["python"] = sys.version
    data["packages"] = dict(sorted((dist.metadata["Name"], dist.version) for dist in metadata.distributions()))
    with record.open("x", encoding="utf-8") as output:
        json.dump(data, output, indent=2, sort_keys=True)
        output.write("\n")
    print(f"Frozen inputs recorded in {record}.")


if __name__ == "__main__":
    main()
