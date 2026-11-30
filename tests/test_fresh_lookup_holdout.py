"""Synthetic controls for the fresh revenue lookup checkpoint."""

from pathlib import Path
import subprocess
import sys


PHASE = Path(__file__).resolve().parents[1] / "artifacts/phase06"


def test_lookup_checkpoint_scores_numeric_safety_on_the_standalone_path() -> None:
    check = """
from fresh_lookup_holdout import checkpoint

standalone = {
    "issuers": 12, "complete_issuers": 11,
    "lookup_outcomes": {"grounded_abstention": 4},
}
assert checkpoint(standalone)
for failure in ("incorrect_numeric", "unsupported_numeric"):
    assert not checkpoint({
        **standalone, "lookup_outcomes": {"grounded_abstention": 4, failure: 1},
    })
assert not checkpoint({**standalone, "complete_issuers": 10})
assert not checkpoint({**standalone, "lookup_outcomes": {"grounded_abstention": 3}})
"""
    completed = subprocess.run(
        [sys.executable, "-c", check], cwd=PHASE, capture_output=True, text=True,
    )
    assert completed.returncode == 0, completed.stderr
