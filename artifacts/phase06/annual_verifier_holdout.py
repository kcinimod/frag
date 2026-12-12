"""Verify a sealed annual revenue runner archive without opening scorer custody."""

import argparse
from collections import defaultdict
from io import BytesIO
from pathlib import Path
import sys
from zipfile import ZipFile

from prepare_fresh_live_lookup import cases, make_source, verify_entry_allowlist
from revenue_extraction_fresh_replay import block_sockets
from verify_expanded_extraction import Record, digest, load, require


def verify_runner_archive(payload: bytes, expected_sha256: str) -> Record:
    """Validate the exact bytes the lookup worker will open."""
    require(digest(payload) == expected_sha256, "runner archive SHA-256")
    with ZipFile(BytesIO(payload)) as runner:
        manifest = load(runner.read("manifest.json"))
        require(set(manifest) == {"cohort", "sources", "questions"} and manifest["cohort"] == "held_out",
                "runner manifest allowlist")
        sources = manifest["sources"]
        questions = manifest["questions"]
        require(len(sources) == len({source["accession"] for source in sources}) == 12, "12 original filings")
        require(len({int(source["cik"]) for source in sources}) == 12, "12 distinct registrants")
        require(len(questions) == len({question["case_id"] for question in questions}) == 40, "40 unique questions")
        members = {"manifest.json"}
        for source in sources:
            accession = source["accession"]
            members.update({f"{accession}/original.htm", f"{accession}/submissions.json"})
        verify_entry_allowlist(runner, members)

        years_by_filing: dict[str, list[int]] = defaultdict(list)
        for question in questions:
            years_by_filing[question["accession"]].append(question["fiscal_year"])
        ordered_questions: list[Record] = []
        for index, source in enumerate(sources):
            accession = source["accession"]
            original = runner.read(f"{accession}/original.htm")
            submissions = runner.read(f"{accession}/submissions.json")
            require(source == make_source(source["ticker"], int(source["cik"]), original, submissions),
                    (accession, "runner source manifest"))
            has_absence_control = index < 4
            filing_years = years_by_filing[accession]
            years = sorted(set(filing_years), reverse=True)
            require(len(filing_years) == len(years) == 3 + has_absence_control,
                    (accession, "runner question count for filing"))
            if has_absence_control:
                require(years[3] == years[2] - 1, (accession, "runner absence control year"))
            filing_questions, _ = cases(source, {"statement_period_inventory": years[:3]}, absence=has_absence_control)
            ordered_questions.extend(filing_questions)
        require(ordered_questions == questions, "frozen runner question order and fields")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runner", type=Path)
    parser.add_argument("--sha256", required=True, help="Runner archive SHA-256 from the accepted custody receipt")
    args = parser.parse_args()
    sys.addaudithook(block_sockets)
    manifest = verify_runner_archive(args.runner.read_bytes(), args.sha256.lower())
    print(f"Verified {len(manifest['sources'])} filings and {len(manifest['questions'])} questions.")


if __name__ == "__main__":
    main()
