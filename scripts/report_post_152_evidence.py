"""Corroborate frozen score gains against independently reviewed original passages."""

from zipfile import ZipFile


# These focused reviews predate the integrated run. The frozen scorer checks
# the exact statement cell, reporting interval, amount, year name, and required
# note groups. Reopen the material passages independently of the live reply.
FOCUSED_REVIEW = {
    "WING-2022": (157, (721284, 715459, 717345, 719264, 1378734)),
    "WING-2023": (157, (720658, 714684, 716777, 718697, 1378165)),
    "BDX-2023": (158, (1158727, 1604126, 1607567, 1615791)),
    "J-2023": (159, (1435493, 1820967, 1824186, 3091500)),
    "J-2024": (159, (1434588, 1820967, 1824186, 3090594, 2426759, 3251438)),
    "J-2025": (159, (1433683, 1820967, 1824186, 3089687, 2426759, 1937963)),
    "HEI-2023": (160, (847068, 1257484, 1297754, 1316295, 1363211, 1395013, 1365828)),
    "HEI-2024": (160, (846503, 1257484, 1297754, 1316295, 1335278, 1367951)),
    "HEI-2025": (160, (845939, 1257484, 1297754, 1316295, 1335278, 1367951)),
}


def corroborate_gains(runner_path, dispositions):
    from live_revenue_lookup import reopen_citation
    from whole_filing_measurement import file_inputs

    corroborated = {}
    with ZipFile(runner_path) as runner:
        for source, original, questions in file_inputs(runner):
            digest = source["file_sha256"]["original.htm"]
            for question in questions:
                key = question["case_id"]
                if key not in FOCUSED_REVIEW or key not in dispositions:
                    continue
                case = dispositions[key]
                if "supported_answer" not in case["gains"]:
                    continue
                ticket, positions = FOCUSED_REVIEW[key]
                candidate = case["candidate"]
                value = candidate["original_fact_locators"]["value"]
                if (value["line"], value["character"]) != (8, positions[0]):
                    continue
                citations = []
                html_line = original.decode("utf-8-sig").split("\n")[7]
                for position in positions:
                    locator = {"line": 8, "character": position}
                    cell = html_line[position - 1:position + 3].lower().startswith(("<td", "<th"))
                    excerpt = reopen_citation(original, digest, {
                        "title": "Focused original evidence", "locator": locator,
                        **({"context_locators": {}} if cell else {"original_element": True}),
                    })
                    if not isinstance(excerpt, str):
                        break
                    citations.append({"locator": locator, "excerpt": excerpt})
                if len(citations) == len(positions):
                    corroborated[key] = {
                        "focused_review_issue": ticket, "accession": source["accession"], "sha256": digest,
                        "gain": "supported_answer", "citations": citations,
                    }
    return corroborated
