"""Open the unified Ask workspace in desktop and mobile Chromium."""

import gzip
import json
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from typing import Any
from unittest.mock import patch

from playwright.sync_api import Page, expect, sync_playwright
from werkzeug.serving import make_server

from frag import sec
from frag.collection import CollectionIndex
from frag.store import SourceStore
from frag.web import create_app

ROOT = Path(__file__).resolve().parents[1]
ACCESSION = "0001045810-25-000023"
SUBMISSIONS = f"{sec.SUBMISSIONS_URL}/CIK0001045810.json"
FILING = f"{sec.ARCHIVES_URL}/1045810/{ACCESSION.replace('-', '')}/nvda-20250126.htm"


def interpret(payload: dict[str, Any]) -> str:
    question = " ".join(item["content"] for item in payload["messages"] if item["role"] == "user")
    issuer = next((name for name in ("NVIDIA", "NVDA") if name in question), None)
    years = list(dict.fromkeys(int(year) for year in re.findall(r"FY(\d{4})", question)))
    return json.dumps({
        "operation": "clarify" if not issuer else "growth" if len(years) == 2 else "lookup",
        "issuer": issuer, "years": (years or [2023]) if issuer else [],
        "equal_length": False, "clarification": None if issuer else "issuer",
    })


def submit(page: Page, question: str) -> None:
    page.get_by_role("textbox", name="Question", exact=True).fill(question)
    page.get_by_role("button", name="Ask", exact=True).click()


def expect_annual_routes(page: Page) -> None:
    for name, status in (
        ("Resolve request", "Finished"), ("Find or acquire filing", "Finished"),
        ("Prepare annual evidence", "Finished"), ("Parser observation", "Finished"),
        ("Model observation", "Skipped"), ("Review disclosures", "Skipped"),
        ("Reuse verified disclosures", "Finished"), ("Retrieve evidence", "Finished"),
        ("Check evidence", "Finished"), ("Return outcome", "Finished"),
    ):
        expect(page.get_by_role("button", name=f"{name} {status}", exact=True)).to_be_visible()
    expect(page.locator('.trace-connector[data-route=branch][data-taken=false]')).not_to_have_count(0)
    expect(page.locator('.trace-connector[data-route=branch][data-taken=true]')).not_to_have_count(0)


def main() -> None:
    original = gzip.decompress((ROOT / "artifacts/phase06/originals/nvda-20250126.htm.gz").read_bytes())
    release = Event()
    release_scope = Event()
    transport: list[str] = []
    routes = {
        sec.TICKER_INDEX_URL: json.dumps({"0": {"ticker": "NVDA", "title": "NVIDIA CORP", "cik_str": 1045810}}).encode(),
        SUBMISSIONS: json.dumps({"name": "NVIDIA CORP", "filings": {"recent": {
            "form": ["10-K"], "filingDate": ["2025-02-26"], "reportDate": ["2025-01-26"],
            "accessionNumber": [ACCESSION], "primaryDocument": ["nvda-20250126.htm"],
        }}}).encode(),
        FILING: original,
    }

    def fetch(url: str, _agent: str, _content_types: frozenset[str]) -> bytes:
        transport.append(url)
        if url == FILING and not release.wait(20):
            raise TimeoutError("Browser did not release the controlled filing response.")
        return routes[url]

    build_index = CollectionIndex.build

    def load_scope(store: SourceStore, *args: Any, **kwargs: Any) -> CollectionIndex:
        if store.root.exists() and not release_scope.wait(20):
            raise TimeoutError("Browser did not release the controlled index build.")
        return build_index(store, *args, **kwargs)

    with TemporaryDirectory(dir=ROOT / "build") as directory, \
            patch.object(sec, "_fetch_response", fetch), \
            patch.object(CollectionIndex, "build", side_effect=load_scope), \
            patch.dict(os.environ, {"SEC_USER_AGENT": "FRAG browser fixture test@example.invalid"}):
        app = create_app(SourceStore(Path(directory) / "store"), ROOT / "web/dist", intent_model=interpret)
        with make_server("127.0.0.1", 0, app, threaded=True) as server:
            origin = f"http://127.0.0.1:{server.server_port}"
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(channel=os.environ.get("FRAG_BROWSER", "chrome"),
                                                           args=["--disable-background-networking"])
                    desktop = browser.new_page(viewport={"width": 1440, "height": 900})
                    desktop.goto(origin)
                    expect(desktop.get_by_role("button", name="Ask", exact=True)).to_have_count(1)
                    expect(desktop.get_by_role("combobox", name="Retrieval mode")).to_have_count(0)
                    left = desktop.locator("#ask-trace-panel").bounding_box()
                    right = desktop.locator("#ask-chat-panel").bounding_box()
                    assert left and right and left["x"] + left["width"] <= right["x"]
                    assert left["x"] < 40 and 1440 - right["x"] - right["width"] < 40
                    submit(desktop, "What was FY2025 revenue?")
                    expect(desktop.get_by_text("Name one company or ticker", exact=False)).to_be_visible()
                    expect(desktop.locator('.trace-connector[data-route=bypass][data-taken=true]')).not_to_have_count(0)
                    assert not transport
                    desktop.reload()
                    expect(desktop.get_by_placeholder("Reply to the clarification")).to_be_visible()
                    submit(desktop, "NVIDIA")
                    expect(desktop.get_by_role("button", name=re.compile("Find or acquire filing Running"))).to_be_visible()
                    release.set()
                    retrieving = desktop.get_by_role("button", name=re.compile("Retrieve evidence Running"))
                    expect(retrieving).to_be_visible()
                    retrieval_id = retrieving.get_attribute("data-stage-id")
                    assert retrieval_id
                    retrieving.click()
                    release_scope.set()
                    first = desktop.get_by_role("link", name=re.compile("130,497.*Open original evidence"))
                    expect(first).to_be_visible()
                    expect_annual_routes(desktop)
                    retrieval_stage = desktop.get_by_role("button", name=re.compile("Retrieve evidence Finished"))
                    expect(retrieval_stage).to_have_attribute("data-stage-id", retrieval_id)
                    expect(desktop.get_by_role("button", name=re.compile("Load evidence scope"))).to_have_count(0)
                    retrieval_details = desktop.get_by_role("region", name="Stage details")
                    expect(retrieval_details).to_contain_text("Snapshot id")
                    expect(retrieval_details).to_contain_text("Ranked candidates")
                    retrieval_details.get_by_role("button", name="Close stage details").click()
                    cold_trace = desktop.url
                    assert transport == [sec.TICKER_INDEX_URL, SUBMISSIONS, FILING]
                    submit(desktop, "What was revenue in FY2023?")
                    expect(desktop.locator(".ask-turn").last.get_by_text("Name one company or ticker", exact=False)).to_be_visible()
                    assert len(transport) == 3
                    desktop.get_by_role("button", name="Ask a different question").click()
                    expect(desktop.get_by_role("textbox", name="Question", exact=True)).to_be_visible()
                    submit(desktop, "NVIDIA")
                    expect(desktop.locator(".ask-turn").last.get_by_text("Name the fiscal year", exact=False)).to_be_visible()
                    assert len(transport) == 3
                    desktop.get_by_role("link", name="View trace for NVIDIA", exact=True).first.click()
                    assert desktop.url == cold_trace
                    expect_annual_routes(desktop)
                    desktop.get_by_role("textbox", name="Question").fill("NVIDIA FY2024 revenue")
                    desktop.get_by_role("region", name="Trace run").get_by_role("link", name="Open source filing").click()
                    drawer = desktop.get_by_role("dialog", name="Sources")
                    expect(drawer.get_by_role("heading", name="NVIDIA CORP")).to_be_visible()
                    expect(drawer.get_by_role("link", name=re.compile("NVIDIA CORP.*FY2025"))).to_be_visible()
                    expect(drawer.get_by_text(ACCESSION, exact=True)).to_be_visible()
                    expect(drawer.get_by_role("button", name=re.compile("Find filings|Preserve source|Download"))).to_have_count(0)
                    expect(drawer.locator("input[type=file]")).to_have_count(0)
                    desktop.keyboard.press("Escape")
                    expect(drawer).to_be_hidden()
                    assert desktop.url == cold_trace
                    expect(desktop.get_by_role("textbox", name="Question")).to_have_value("NVIDIA FY2024 revenue")
                    expect_annual_routes(desktop)

                    mobile = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
                    mobile.goto(origin)
                    expect(mobile.get_by_role("button", name="Chat", exact=True)).to_have_attribute("aria-pressed", "true")
                    expect(mobile.locator("#ask-trace-panel")).to_be_hidden()
                    submit(mobile, "NVDA FY2023 revenue")
                    answer = mobile.get_by_role("link", name=re.compile("26,974.*Open original evidence"))
                    expect(answer).to_be_visible()
                    mobile.get_by_role("textbox", name="Question").fill("NVIDIA FY2024 revenue")
                    answer.tap()
                    evidence = mobile.get_by_role("region", name="Evidence for this answer")
                    expect(evidence).to_be_visible()
                    with mobile.expect_popup() as opened:
                        evidence.get_by_role("link", name=re.compile("FY2023.*revenue cell", re.I)).tap()
                    excerpt = opened.value
                    expect(excerpt.locator("body")).to_contain_text("26,974")
                    excerpt.close()
                    evidence.get_by_role("button", name="Close evidence").tap()
                    mobile.get_by_role("region", name="Chat").get_by_role("link", name="Open source filing").tap()
                    mobile_drawer = mobile.get_by_role("dialog", name="Sources")
                    expect(mobile_drawer.get_by_role("heading", name="NVIDIA CORP")).to_be_visible()
                    mobile_drawer.get_by_text(re.compile(r"FY2023.*Verified")).tap()
                    with mobile.expect_popup() as source_excerpt:
                        mobile_drawer.get_by_role("link", name="Open original revenue cell").tap()
                    expect(source_excerpt.value.locator("body")).to_contain_text("26,974")
                    source_excerpt.value.close()
                    mobile_drawer.get_by_role("button", name="Close sources").tap()
                    expect(mobile.get_by_role("textbox", name="Question")).to_have_value("NVIDIA FY2024 revenue")
                    mobile.get_by_role("button", name="Trace", exact=True).tap()
                    expect_annual_routes(mobile)
                    stage = mobile.get_by_role("button", name=re.compile("Find or acquire filing Finished"))
                    stage.tap()
                    panel = mobile.get_by_role("region", name="Stage details")
                    expect(panel).to_contain_text("reused")
                    panel.get_by_role("button", name="Close stage details").tap()
                    mobile.get_by_role("button", name="Chat", exact=True).tap()
                    expect(mobile.get_by_role("textbox", name="Question")).to_have_value("NVIDIA FY2024 revenue")
                    expect(answer).to_be_visible()
                    assert mobile.evaluate("document.documentElement.scrollWidth <= innerWidth")
                    submit(mobile, "How did NVIDIA revenue grow from FY2021 to FY2023?")
                    expect(mobile.locator(".ask-turn").last.get_by_text(
                        "FY2021 original SEC 10-K unavailable", exact=False)).to_be_visible()
                    mobile.get_by_role("button", name="Trace", exact=True).tap()
                    expect(mobile.get_by_role("button", name=re.compile("Recover context Finished"))).to_be_visible()
                    expect(mobile.locator('.trace-connector[data-route=return][data-taken=true]')).to_have_count(1)
                    assert transport[:3] == [sec.TICKER_INDEX_URL, SUBMISSIONS, FILING]
                    assert all(url in (sec.TICKER_INDEX_URL, SUBMISSIONS) for url in transport[3:])
                    legacy_source = app.test_client().get('/api/sources').get_json()["sources"][0]["source_id"]
                    legacy = browser.new_page()
                    legacy.goto(f"{origin}/sources?source={legacy_source}")
                    expect(legacy.get_by_role("dialog", name="Sources").get_by_text(ACCESSION, exact=True)).to_be_visible()
                    print("Desktop and mobile Ask passed. One cold acquisition, offline reuse, and original evidence reopened.")
                    browser.close()
            finally:
                release.set()
                release_scope.set()
                server.shutdown()
                thread.join(timeout=5)


if __name__ == "__main__":
    (ROOT / "build").mkdir(exist_ok=True)
    main()
