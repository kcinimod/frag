"""Measure the refined applicability instruction in the frozen #168 annual lookup."""

import argparse
from functools import partial
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile

from compare_bounded_disclosure_review import EVIDENCE, PUBLIC, ROOT, evaluate
from compare_disclosure_challenger import CAPTURE_SHA, CHALLENGER, TEMPLATE_ARGS, check_hash, require

LOOKUP_REVISION = "0624ba66f947e3074ec90114285e52167be9bb77"
RECORD = PUBLIC / "stronger-disclosure-review" / "prompt-refinement"
PROMPT_SHA = "411979cd1323ce454276ab8d0b9470a563b7be0f665a9ddfb3a930abc2a2cca2"
GRAPH_SCOPE = (
    "In this graph request, scope_under_review means the topic as expressed by the particular nominated "
    "disclosure. Use the nominated passage and opened excerpts as evidence. The prior reason describes "
    "an earlier model decision. It supplies no filing evidence. If the evidence is insufficient and eligible "
    "context may resolve the missing link, you may return one open action using an available kind and locator. "
    "Otherwise return one decide action under the supplied schema.\n\n"
)


def refined_request(system: str, request: dict) -> dict:
    messages = request["messages"]
    evidence = json.loads(messages[-1]["content"])
    if not evidence["opened"]:
        return request
    updated = request | {"messages": [messages[0] | {"content": system}, *messages[1:]]}
    # Match the schema property order used in the winning fixed-context run.
    return json.loads(json.dumps(updated, sort_keys=True, ensure_ascii=False))


def run(output: Path, replay: Path | None, runtime_root: Path | None, revision: str) -> None:
    subprocess.run(
        ["git", "diff", "--exit-code", LOOKUP_REVISION, "--", "src", "pyproject.toml", "uv.lock"],
        cwd=ROOT, check=True,
    )
    prompt = (RECORD / "disclosure-reasons.txt").read_text(encoding="utf-8").strip()
    require(sha256(prompt.encode()).hexdigest() == PROMPT_SHA, "The selected instruction differs.")
    prompt = prompt.replace("Return exactly one decide claim.", "When concluding, return exactly one decide claim.")
    historical = EVIDENCE / "final-capture.zip"
    check_hash(historical, CAPTURE_SHA)
    evaluate(
        output, replay, runtime_root, revision, graph_request=partial(refined_request, GRAPH_SCOPE + prompt),
        weights=CHALLENGER, template_args=TEMPLATE_ARGS,
    )
    with ZipFile(historical) as archive:
        historical_rows = json.loads(archive.read("comparison.json"))["cases"]
    rows = json.loads((output / "comparison.json").read_bytes())["cases"]
    require(rows.keys() == historical_rows.keys() and all(
        row["baseline"] == historical_rows[key]["candidate"]
        and row["baseline_stage"] == historical_rows[key]["candidate_stage"]
        for key, row in rows.items()
    ), "The frozen baseline outcomes or stopping points differ from #168.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--revision", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--replay", type=Path)
    mode.add_argument("--runtime-root", type=Path)
    args = parser.parse_args()
    run(args.output, args.replay, args.runtime_root, args.revision)
