"""Seal or verify the independent original-filing reference for issue #124."""

import argparse
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

from prepare_fresh_live_lookup import CustodyProtocol, family_metadata, seal, verify_archives, whole_filing_history
from revenue_extraction_fresh_replay import block_sockets
from verify_expanded_extraction import PHASE, Record, digest, load, require


PUBLIC = PHASE / "annual-lookup-evaluation"


def history() -> tuple[dict[str, list[Record]], dict[str, str]]:
    inventories, hashes = whole_filing_history()
    inputs = {
        "issue109_issue110": "whole-filing-cohort/custody/sealed/runner/inputs.zip",
        "expanded_development": "expanded-extraction/development-inputs.zip",
        "issue120_issue123": "model-periods/inputs.zip",
    }
    for label, filename in inputs.items():
        data = (PHASE / filename).read_bytes()
        hashes[filename] = digest(data)
        with ZipFile(PHASE / filename) as archive:
            sources = load(archive.read("manifest.json"))["sources"]
            for source in sources:
                submissions = f"{source['accession']}/submissions.json"
                if submissions in archive.namelist():
                    source.update(family_metadata(load(archive.read(submissions)), {"family_names": [], "family_ciks": []}))
            inventories[label] = sources
    return inventories, hashes


PROTOCOL = CustodyProtocol(
    124, PUBLIC, PUBLIC / "BRIEF.md", "issue124_migration_audit",
    "runner archive only after freezing both lookup arms and the scorer", history,
)


def check_selection_revision(revision: str) -> None:
    root = PHASE.parents[1]
    for path in (PROTOCOL.eligibility, PUBLIC / "order.json"):
        relative = path.relative_to(root).as_posix()
        frozen = subprocess.check_output(["git", "cat-file", "blob", f"{revision}:{relative}"], cwd=root)
        require(frozen == path.read_bytes(), ("selection freeze", relative))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    prepare = subparsers.add_parser("seal")
    prepare.add_argument("downloads", type=Path)
    prepare.add_argument("selection", type=Path)
    prepare.add_argument("custody", type=Path)
    prepare.add_argument("--selection-revision", required=True)
    verify = subparsers.add_parser("verify")
    verify.add_argument("custody", type=Path)
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    if args.command == "seal":
        check_selection_revision(args.selection_revision)
        receipt = seal(args.downloads, args.selection, args.custody, args.selection_revision, PROTOCOL)
    else:
        path = args.custody / "receipt.json"
        check_selection_revision(load(path.read_bytes())["selection_revision"])
        receipt = verify_archives(args.custody, path, PROTOCOL)
    print(receipt["archives"])


if __name__ == "__main__":
    main()
