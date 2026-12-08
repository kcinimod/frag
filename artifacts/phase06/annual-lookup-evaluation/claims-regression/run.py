"""Measure and replay the revised claims protocol on the opened #124 cohort."""

from contextlib import nullcontext
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile


OUTPUT = Path(__file__).resolve().parent
ROOT = OUTPUT.parents[1]
PHASE = ROOT / "artifacts/phase06"
REVISION = "e9f32241031657edf2da849a1d9deb7032b92b09"
FREEZE = "5a62023f7f2dc1ed0848df231f3cd11a37b64763"
sys.path.insert(0, str(PHASE))

from annual_lookup_measurement import ALIAS, PUBLIC, frozen_config, require
from live_revenue_lookup import SETTINGS_PATH, SETTINGS_SHA
from revenue_selection_acceptance import runtime_hashes
from whole_filing_measurement import check_hash, git, local_server, read_record


def extract(path, directory, prefix=None):
    with ZipFile(path) as archive:
        members = [name for name in archive.namelist() if prefix is None or name.startswith(prefix)]
        archive.extractall(directory, members)


def capture(directory, runner, retained=None):
    directory.mkdir(exist_ok=False)
    snapshot = OUTPUT / "snapshot"
    env = os.environ | {
        "PYTHONPATH": os.pathsep.join(str(snapshot / part) for part in ("src", "artifacts/phase06", "scripts")),
        "PYTHONNOUSERSITE": "1",
    }
    command = [sys.executable, str(PHASE / "annual_lookup_measurement.py"),
               "candidate", str(runner), str(directory), "--worker"]
    if retained is not None:
        command += ["--replay", str(retained)]
    with local_server(directory, settings, ALIAS) if retained is None else nullcontext():
        subprocess.run(command, cwd=snapshot, env=env, check=True)


def score(paths, destination, timings=None):
    command = [sys.executable, str(PHASE / "score_annual_lookup_measurement.py"),
               str(custody), str(paths), str(destination), "--freeze-revision", FREEZE]
    if timings is not None:
        command += ["--timings", str(timings)]
    subprocess.run(command, cwd=ROOT, check=True)


_, archives = frozen_config(FREEZE)
check_hash(SETTINGS_PATH, SETTINGS_SHA)
settings = read_record(SETTINGS_PATH)["settings"]
check_hash(ROOT / ".frag-model/challengers" / settings["weights"]["filename"], settings["weights"]["sha256"])
require(runtime_hashes(ROOT / "build/llama-b6500-vulkan/llama-server.exe") == settings["runtime_file_sha256"],
        "Local runtime differs from the original #124 run.")
with ZipFile(BytesIO(git("archive", "--format=zip", REVISION))) as archive:
    archive.extractall(OUTPUT / "snapshot")
custody = OUTPUT / "custody"
runner = custody / "runner/inputs.zip"
extract(PUBLIC / "custody.zip", custody)
for key, sha in archives.items():
    check_hash(custody / key, sha)
live, replay = OUTPUT / "live", OUTPUT / "replay"
extract(PUBLIC / "captures.zip", live, prefix="baseline/")
extract(PUBLIC / "captures.zip", replay, prefix="baseline/")
capture(live / "candidate", runner)
score(live, OUTPUT / "score.json.gz", OUTPUT / "timings.json")
capture(replay / "candidate", runner, retained=live / "candidate")
score(replay, OUTPUT / "replay-score.json.gz")
require((OUTPUT / "score.json.gz").read_bytes() == (OUTPUT / "replay-score.json.gz").read_bytes(),
        "Regression score differs on replay.")
before = read_record(PUBLIC / "score.json.gz")
after = read_record(OUTPUT / "score.json.gz")
print(json.dumps({"before": before["totals"], "after": after["totals"],
                  "decision_against_original_baseline": after["decision"]}, indent=2))
