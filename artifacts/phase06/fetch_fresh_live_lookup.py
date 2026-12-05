"""Collect public SEC evidence in a custodian's local working directory."""

import argparse
from pathlib import Path
import subprocess
import time

from prepare_fresh_live_lookup import filing_url
from prepare_fresh_verification import first_filing
from verify_expanded_extraction import PHASE, load


ORDER = PHASE / "fresh-live-lookup/order.json"


def fetch(url: str, destination: Path, agent: str) -> None:
    if destination.is_file():
        return
    partial = destination.with_suffix(".part")
    for _ in range(3):
        time.sleep(0.35)
        result = subprocess.run(
            ["curl", "--fail", "--silent", "--show-error", "--max-time", "45",
             "--user-agent", agent, "--output", str(partial), url],
            check=False,
        )
        if result.returncode == 0:
            partial.replace(destination)
            return
    raise ValueError(f"Failed after three attempts: {url}")


def collect(destination: Path, agent: str, include_reserves: bool, order_path: Path = ORDER) -> None:
    order = load(order_path.read_bytes())
    entries = order["primary"] + (order["reserves"] if include_reserves else [])
    log = []
    for ticker, cik in entries:
        folder = destination / ticker
        folder.mkdir(parents=True, exist_ok=True)
        try:
            fetch(f"https://data.sec.gov/submissions/CIK{cik:010}.json",
                  folder / "submissions.json", agent)
            _, accession, document, end = first_filing(load((folder / "submissions.json").read_bytes()))
            fetch(filing_url(cik, accession, document),
                  folder / "original.htm", agent)
            fetch(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010}.json",
                  folder / "companyfacts.json", agent)
            result = f"{accession} {end}"
        except ValueError as exc:
            result = str(exc)
        line = f"{ticker} {result}"
        print(line, flush=True)
        log.append(line)
    (destination / "retrieval.log").write_text("\n".join(log) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--user-agent", required=True, help="Organization and monitored email contact for SEC requests.")
    parser.add_argument("--include-reserves", action="store_true")
    parser.add_argument("--order", type=Path, default=ORDER)
    args = parser.parse_args()
    words = args.user_agent.split()
    if len(words) < 2 or "@" not in words[-1].strip("@"):
        parser.error("--user-agent must include an organization and monitored email contact")
    collect(args.destination, args.user_agent, args.include_reserves, args.order)
