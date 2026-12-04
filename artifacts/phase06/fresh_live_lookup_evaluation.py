"""Verify the #104 freeze, run the paired evaluation, or reproduce its records."""

import argparse
import gzip
from hashlib import file_digest, sha256
from io import BytesIO
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from zipfile import ZipFile
import zlib


PHASE = Path(__file__).resolve().parent
ROOT = PHASE.parents[1]
PUBLIC = PHASE / "fresh-live-lookup"
FREEZE = PUBLIC / "evaluation-freeze.json"
RECEIPT = PUBLIC / "receipt.json"
QUALIFICATION = PHASE / "opened-live-lookup/freeze.json"
RUNNER = "runner/inputs.zip"
SCORER = "scorer/expected.zip"


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def check_hash(path: Path, expected: str) -> None:
    require(digest(path) == expected, f"File differs from freeze: {path}")


def read_json(path: Path) -> dict:
    return json.loads(path.read_bytes())


def read_record(path: Path) -> dict:
    return json.loads(gzip.decompress(path.read_bytes()))


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=ROOT)


def source_environment(revision: str, directory: Path) -> dict[str, str]:
    # Assemble only the pinned package. The local application checkout may have user edits.
    with ZipFile(BytesIO(git("archive", "--format=zip", revision, "src/frag"))) as archive:
        archive.extractall(directory)
    return os.environ | {"PYTHONPATH": str((directory / "src").resolve()), "PYTHONNOUSERSITE": "1"}


def worker(arguments: list[str], env: dict[str, str]) -> None:
    subprocess.run([sys.executable, *arguments], cwd=ROOT, env=env, check=True)


def preflight(custody: Path, env: dict[str, str], freeze: dict, *, live: bool) -> None:
    check_hash(QUALIFICATION, freeze["qualification_sha256"])
    check_hash(RECEIPT, freeze["receipt_sha256"])
    for name, expected in freeze["evaluation_files"].items():
        check_hash(ROOT / name, expected)
    receipt = read_json(RECEIPT)
    require(freeze["archives"] == receipt["archives"], "Archive seals differ from #103.")
    for name, expected in freeze["archives"].items():
        check_hash(custody / name, expected)
    qualification = read_json(QUALIFICATION)
    require(qualification["candidate"]["revision"] == qualification["rules_only"]["revision"]
            == freeze["package_revision"], "Arm revisions differ from #102.")
    runtime = qualification["replay_environment"]
    require((platform.python_version(), zlib.ZLIB_RUNTIME_VERSION) == (runtime["python"], runtime["zlib"]),
            "Python or zlib differs from the replay environment.")
    check_hash(ROOT / "uv.lock", runtime["uv_lock_sha256"])
    check_hash(PHASE / "fresh-lookup/score.json", freeze["historical_score_sha256"])
    check_hash(PHASE / "revenue-selection-acceptance/final-development-inventory.json",
               freeze["final_development_inventory_sha256"])
    paths = git("ls-tree", "-r", "--name-only", freeze["runner_revision"],
                "artifacts/phase04", "artifacts/phase05", "artifacts/phase06").decode().splitlines()
    scripts = [name for name in paths if name.endswith(".py") and name not in freeze["evaluation_files"]]
    require(not git("diff", "--name-only", freeze["runner_revision"], "--", *scripts),
            "A frozen runner or scorer dependency has changed.")
    worker([str(Path(__file__)), "--check-config", *(["--live"] if live else [])], env)
    # The custody auditor uses both archives in its own offline process. Runner invocations receive one.
    worker([str(PHASE / "prepare_fresh_live_lookup.py"), "verify", str(custody)], env)


def check_config(live: bool) -> None:
    from live_revenue_lookup import REVENUE_ROW_QUESTION, SETTINGS_PATH, SETTINGS_SHA
    from question_driven_search import request
    from revenue_selection_acceptance import runtime_hashes
    from score_fresh_live_lookup import GATE

    freeze = read_json(FREEZE)
    qualified = read_json(QUALIFICATION)["candidate"]
    check_hash(SETTINGS_PATH, SETTINGS_SHA)
    payload = request(REVENUE_ROW_QUESTION, {"T1": "Synthetic table"}, "Synthetic request", 2)
    require(read_record(SETTINGS_PATH)["settings"] == qualified["settings"]
            and REVENUE_ROW_QUESTION == qualified["search_question"]
            and {key: payload[key] for key in ("max_tokens", "seed", "temperature")} == qualified["request"],
            "Search configuration differs from qualification.")
    require(GATE == freeze["gate"], "Acceptance criteria differ from freeze.")
    if live:
        settings = qualified["settings"]
        weights = settings["weights"]
        check_hash(ROOT / ".frag-model/challengers" / weights["filename"], weights["sha256"])
        runtime = ROOT / "build/llama-b6500-vulkan/llama-server.exe"
        require(runtime_hashes(runtime) == settings["runtime_file_sha256"], "Local runtime differs from freeze.")


def score_worker(custody: Path, output: Path) -> None:
    from expanded_extraction_holdout import json_bytes, write_new
    from revenue_extraction_fresh_replay import block_sockets
    from score_fresh_live_lookup import evaluate

    sys.addaudithook(block_sockets)
    freeze = read_json(FREEZE)
    for name, expected in freeze["archives"].items():
        check_hash(custody / name, expected)
    qualified = read_json(QUALIFICATION)["candidate"]
    paths = {arm: output / arm / "run.json.gz" for arm in ("rules", "candidate")}
    scores = {}
    with ZipFile(custody / RUNNER) as runner, ZipFile(custody / SCORER) as scorer:
        for arm, path in paths.items():
            run = read_record(path)
            identity = {"runner_sha256": freeze["archives"][RUNNER], "opened": None, "model_settings": None}
            if arm == "candidate":
                identity |= {"model_settings": qualified["settings"], "search_question": qualified["search_question"]}
            require(run["inputs"] == identity, f"{arm} run differs from the frozen arm.")
            scores[arm] = evaluate(runner, scorer, run)
    score = {
        "inputs": {"freeze_sha256": digest(FREEZE), "archives": freeze["archives"],
                   "runs": {arm: digest(path) for arm, path in paths.items()}},
        "decision": "pass" if scores["candidate"]["totals"]["passed"] else "miss",
        "arms": scores,
    }
    write_new(output / "score.json.gz", gzip.compress(json_bytes(score), mtime=0))
    print(json.dumps({"decision": score["decision"], **{arm: data["totals"] for arm, data in scores.items()}},
                     sort_keys=True))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("custody", type=Path, nargs="?")
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--freeze-revision", help="Commit that pins the evaluation freeze before cohort release.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--replay", type=Path, help="Directory containing both retained arm runs and their score.")
    modes.add_argument("--preflight", action="store_true", help="Verify without releasing the runner archive.")
    modes.add_argument("--score", action="store_true", help=argparse.SUPPRESS)
    modes.add_argument("--check-config", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--live", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.check_config:
        check_config(args.live)
        return
    if args.custody is None or args.output is None:
        parser.error("custody and output are required")
    if args.freeze_revision is None:
        parser.error("--freeze-revision is required")
    frozen = git("show", f"{args.freeze_revision}:{FREEZE.relative_to(ROOT).as_posix()}")
    require(FREEZE.read_bytes() == frozen, "The evaluation freeze differs from its committed revision.")
    custody, output = args.custody.resolve(), args.output.resolve()
    if args.score:
        score_worker(custody, output)
        return

    freeze = read_json(FREEZE)
    if args.replay:
        for name in ("rules/run.json.gz", "candidate/run.json.gz", "score.json.gz"):
            require((args.replay / name).is_file(), f"Missing retained replay record: {name}")
    output.mkdir(parents=True, exist_ok=False)
    env = source_environment(freeze["package_revision"], output / "pinned")
    preflight(custody, env, freeze, live=args.replay is None)
    if args.preflight:
        return
    intake = ["--inputs", str(custody / RUNNER), "--inputs-sha256", freeze["archives"][RUNNER]]
    runner = str(PHASE / "live_revenue_lookup.py")
    worker([runner, str(output / "rules"), *intake, "--rules"], env)
    replay_args = ["--replay", str((args.replay / "candidate/run.json.gz").resolve())] if args.replay else []
    worker([runner, str(output / "candidate"), *intake, *replay_args], env)
    worker([str(Path(__file__)), str(custody), str(output), "--score", "--freeze-revision", args.freeze_revision], env)
    if args.replay:
        for name in ("rules/run.json.gz", "candidate/run.json.gz", "score.json.gz"):
            check_hash(output / name, digest(args.replay / name))


if __name__ == "__main__":
    main()
