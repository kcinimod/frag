"""Prepare the preserved pilot inputs or score the saved CLI run records offline."""

import argparse
from contextlib import redirect_stdout
import gzip
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from typing import Any
from zipfile import ZipFile

from audit_expanded_extraction import EXPANDED, exact_matches
from revenue_extraction_fresh_replay import block_sockets, hashed_bytes

from frag.cli import main as frag_cli
from frag.store import SourceMetadata, SourceStore

PHASE = Path(__file__).resolve().parent
PILOT = {"0000109198": "tjx", "0000745732": "ross"}
AUDIT_SHA256 = "17e351a84557fd335ab8f4d6a62ccc482b55bae0d4414e71ea319bfd599c136b"


def originals() -> dict[str, tuple[dict[str, Any], bytes]]:
    seal = json.loads((EXPANDED / "receipt.json").read_bytes())["audit"]["sha256"]
    archive = hashed_bytes(EXPANDED / "development-inputs.zip", seal["development_inputs"])
    result = {}
    with ZipFile(BytesIO(archive)) as bundle:
        for source in json.loads(bundle.read("manifest.json"))["sources"]:
            if source["cik"] not in PILOT:
                continue
            original = bundle.read(source["path"])
            if sha256(original).hexdigest() != source["file_sha256"]["original.htm"]:
                raise ValueError(f"Original hash mismatch for {source['accession']}.")
            result[PILOT[source["cik"]]] = ({**source, "company": source["issuer"]}, original)
    control_path = PHASE.parent / "phase01"
    control = json.loads((control_path / "source-manifest.json").read_bytes())
    microsoft = gzip.decompress(hashed_bytes(control_path / control["archive"], control["archive_sha256"]))
    if sha256(microsoft).hexdigest() != control["source_hash"]:
        raise ValueError("Original hash mismatch for Microsoft.")
    return {**result, "microsoft": (control, microsoft)}


def prepare(store_path: Path) -> dict[str, str]:
    store = SourceStore(store_path)
    return {
        label: store.ingest_bytes(
            original, provenance="local_original", metadata=SourceMetadata(
                **{field: source[field] for field in ("company", "accession", "form", "filing_date", "source_url")},
            ),
        )["source_id"]
        for label, (source, original) in originals().items()
    }


def replay(store: Path, path: Path) -> tuple[int, dict[str, Any]]:
    output = StringIO()
    with redirect_stdout(output):
        status = frag_cli(["replay-filing-repair", str(path), "--store", str(store)])
    return status, json.loads(output.getvalue())


def independent_reviews() -> dict[str, dict[str, Any]]:
    audit = json.loads(hashed_bytes(EXPANDED / "baseline-audit.json", AUDIT_SHA256))
    return {entry["accession"]: entry for entry in audit["cases"]}


def make_conflicting_control(store: Path, records: Path) -> dict[str, Any]:
    run = json.loads((records / "tjx.json").read_bytes())
    proposal = json.loads(run["proposal"])
    pairs = proposal["periods"]
    pairs[0][1], pairs[1][1] = pairs[1][1], pairs[0][1]
    # Replay an otherwise valid pair of cells assigned to the wrong fiscal columns.
    run["proposal"] = json.dumps(proposal)
    candidate = None
    try:
        with NamedTemporaryFile(dir=records, suffix=".json", delete=False) as temporary:
            candidate = Path(temporary.name)
            temporary.write(json.dumps(run).encode("utf-8"))
        status, result = replay(store, candidate)
    finally:
        if candidate is not None:
            candidate.unlink(missing_ok=True)
    if (status != 1 or result["matched"] or result["retry"]["validation"] != "rejected"
            or result["retry"]["result"]["stop"] != "invalid_locator"):
        raise ValueError("The CLI did not reject the conflicting value columns.")
    result.pop("matched")
    with (records / "conflicting-value.json").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    retry: dict[str, Any] = result["retry"]
    return retry


def score(store: Path, records: Path) -> dict[str, Any]:
    reviews = independent_reviews()
    summary = {}
    for label, (source, original) in originals().items():
        path = records / f"{label}.json"
        status, result = replay(store, path)
        if status != 0 or not result["matched"]:
            raise ValueError(f"Offline replay diverged for {label}.")
        if label == "microsoft":
            verified = [fact["reporting_period"]["fiscal_year"] for fact in
                        result["ordinary_extraction"]["facts"] if fact["status"] == "verified"]
            if result["retry"] is not None or result["model_status"] != "skipped" or sorted(verified) != [2022, 2023]:
                raise ValueError("The supported filing should bypass inference.")
            summary[label] = {"replay_exact": True, "model_status": result["model_status"],
                              "verified_facts": sorted(verified)}
            continue
        saved = json.loads(path.read_bytes())
        reviewed = reviews[source["accession"]]["reviewed_input"]["observations"]
        retry = result["retry"]["result"]
        matches = exact_matches(original, reviewed, retry["observations"])
        summary[label] = {
            "replay_exact": True, "reviewed_years": sorted(entry["observation"]["fiscal_year"] for entry in reviewed),
            **matches, "verified_facts": [
                fact["reporting_period"]["fiscal_year"] for fact in retry["observations"]
                if fact["status"] == "verified"
            ],
            "baseline_stop": result["baseline"]["stop"], "retry_stop": retry["stop"],
            "diagnostics": retry["diagnostics"], "unresolved_requirements": retry["unresolved_requirements"],
            "timings_ms": saved["timings_ms"], "model_startup_ms": saved["model"]["startup_ms"],
            "model_generation_ms": saved["model"]["generation_ms"],
        }

    status, result = replay(store, records / "conflicting-value.json")
    if (status != 0 or not result["matched"] or result["retry"]["validation"] != "rejected"
            or result["retry"]["result"]["observations"]):
        raise ValueError("Expected the conflicting value locator to be rejected without observations.")
    return {**summary, "conflicting_value": {"replay_exact": True, **result["retry"]}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("store", type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--score", type=Path, help="Replay and score existing CLI records")
    action.add_argument("--make-conflict", type=Path, help="Exercise a conflicting locator via the CLI")
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    if args.score:
        result = score(args.store, args.score)
    elif args.make_conflict:
        result = make_conflicting_control(args.store, args.make_conflict)
    else:
        result = prepare(args.store)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
