"""Load and retrieve reviewed layout examples for the on-demand repair pilot."""

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

LAYOUT_GUIDANCE = {
    "spacer_cells": "Within a fiscal column, skip empty spacer cells and choose the visible amount.",
    "unlabeled_revenue_total": (
        "The first visible number may be an amount. Check for a blank label cell and see whether "
        "the row adds up the preceding revenue components."
    ),
    "footnoted_year_header": "Use the original fiscal heading and check which value cell falls under it.",
    "shared_year_end": "Use the shared year-end caption together with the individual fiscal year headings.",
}


@dataclass(frozen=True)
class ReviewedExample:
    id: str
    accession: str
    original_sha256: str
    family_names: frozenset[str]
    family_ciks: frozenset[str]
    stage: str
    clues: frozenset[str]
    layout_excerpt: str

    def overlaps(self, filing: dict[str, Any], original_sha256: str) -> bool:
        return (self.accession == filing["accession"] or self.original_sha256 == original_sha256
                or not self.family_names.isdisjoint(filing["family_names"])
                or not self.family_ciks.isdisjoint([filing["cik"], *filing["family_ciks"]]))


def load_approved_examples(path: Path) -> tuple[ReviewedExample, ...]:
    """Read an explicitly selected versioned library file."""
    library: Any = json.loads(path.read_bytes())
    if (not isinstance(library, dict) or type(library.get("version")) is not int
            or library["version"] != 1 or not isinstance(library.get("examples"), list)):
        raise ValueError("Expected version 1 of the extraction example library.")
    examples = []
    seen = set()
    for entry in library["examples"]:
        if entry["approval"]["status"] != "approved":
            continue
        if entry["validation"]["status"] not in {"corroborated_mapping", "verified_fact"}:
            raise ValueError("Approved extraction examples require an independently checked mapping.")
        example = ReviewedExample(
            entry["id"], entry["accession"], entry["original_sha256"],
            frozenset(entry["issuer_family"]["names"]), frozenset(entry["issuer_family"]["ciks"]),
            entry["failure"]["stage"], frozenset(entry["layout_clues"]), entry["layout_excerpt"],
        )
        if (not example.family_names or not example.family_ciks or not example.clues
                or example.clues - LAYOUT_GUIDANCE.keys() or example.id in seen
                or not isinstance(example.layout_excerpt, str) or not 0 < len(example.layout_excerpt) <= 200):
            raise ValueError("An approved extraction example has invalid identity or layout clues.")
        examples.append(example)
        seen.add(example.id)
    return tuple(examples)


def retrieve_examples(
    examples: tuple[ReviewedExample, ...], *, source: dict[str, Any], original_sha256: str, stage: str,
    clues: set[str],
) -> list[dict[str, Any]]:
    """Return bounded layout guidance without another filing's values or locators."""
    ranked = [
        example for example in examples
        if example.stage == stage and example.clues & clues
        and not example.overlaps(source, original_sha256)
    ]
    # Stable ordering lets the same evidence and library reproduce the same model input.
    ranked.sort(key=lambda example: (-len(example.clues & clues), example.id))
    return [{"id": example.id, "layout": sorted(example.clues), "excerpt": example.layout_excerpt,
             "guidance": [LAYOUT_GUIDANCE[clue] for clue in sorted(example.clues)]}
            for example in ranked[:2]]
