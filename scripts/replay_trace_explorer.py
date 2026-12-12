"""Exercise Trace Explorer against the localhost Flask server and a preserved filing."""

import gzip
import json
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from typing import Any
from unittest.mock import patch

from flask import Response
from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

from frag.store import SourceStore
from frag.web import create_app

ROOT = Path(__file__).resolve().parents[1]
QUESTION = "What was reported consolidated revenue in FY2023?"
COLLECTION_QUESTION = "What was Microsoft's reported consolidated revenue in FY2023?"


def main() -> None:
    release = Event()
    split_sent = Event()
    release_split = Event()
    release_first_stage = Event()
    drop_next_stream = Event()
    fail_planner = Event()
    with TemporaryDirectory() as temp:
        store = SourceStore(Path(temp) / "store")
        archive = ROOT / "artifacts/phase01/originals/msft-20230630.htm.gz"
        source = store.ingest_bytes(gzip.decompress(archive.read_bytes()), provenance="local_original")
        fact = next(fact for fact in source["facts"] if fact["reporting_period"]["fiscal_year"] == 2023)

        def planner(payload: dict[str, Any]) -> str:
            if fail_planner.is_set():
                raise RuntimeError("private planner diagnostic")
            if not release.wait(timeout=30):
                raise TimeoutError
            return json.dumps({"operation": "lookup", "fact_id": fact["fact_id"]})

        app = create_app(store, ROOT / "web/dist", planner=planner)

        @app.after_request
        def vary_stream_chunks(response: Response) -> Response:
            if response.mimetype != "application/x-ndjson":
                return response
            records = iter(response.response)
            if drop_next_stream.is_set():
                drop_next_stream.clear()

                def drop():
                    try:
                        yield next(records)
                        yield next(records)
                    finally:
                        records.close()

                response.response = drop()
            elif not split_sent.is_set():

                def split_and_batch():
                    try:
                        first, second = next(records), next(records)
                        split_sent.set()
                        yield first[:9]
                        if not release_split.wait(timeout=15):
                            raise TimeoutError
                        yield first[9:]
                        if not release_first_stage.wait(timeout=15):
                            raise TimeoutError
                        yield second + next(records)
                        yield from records
                    finally:
                        records.close()

                response.response = split_and_batch()
            return response

        server = make_server("127.0.0.1", 0, app, threaded=True)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        origin = f"http://127.0.0.1:{server.server_port}"
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel=os.environ.get("FRAG_BROWSER", "chrome"))
                page = browser.new_page(viewport={"width": 1200, "height": 900}, has_touch=True)
                page.set_default_timeout(8000)
                question_posts = []
                page.on("request", lambda req: question_posts.append(req)
                        if req.method == "POST" and req.url.endswith("/lookup") else None)
                page.goto(origin + "/traces")
                expect(page.get_by_role("heading", name="Trace Explorer")).to_be_visible()
                assert page.evaluate("document.body.getBoundingClientRect().height >= innerHeight")
                scope = page.get_by_role("combobox", name="Evidence scope", exact=True)
                expect(scope).to_have_value("collection")
                scope.select_option("filing")
                page.get_by_label("Saved filing").select_option(source["source_id"])
                explorer_question = page.get_by_role("textbox", name="Question", exact=True)
                explorer_ask = page.get_by_role("button", name="Ask", exact=True)
                explorer_question.fill(QUESTION)
                explorer_ask.click()
                expect(page.get_by_text("Starting…", exact=True)).to_be_visible()
                assert split_sent.wait(timeout=5)
                release_split.set()
                page.wait_for_url(re.compile(r"/traces\?run="))
                expect(page.get_by_text("Starting…", exact=True)).to_be_visible(timeout=1500)
                expect(page.get_by_role("region", name="Execution flow")).to_have_count(0)
                release_first_stage.set()
                live_planner = page.get_by_role("button", name="Propose plan Running")
                expect(live_planner).to_be_visible()
                flow = page.get_by_role("region", name="Execution flow")
                expect(flow).to_be_visible(timeout=1500)
                assert live_planner.evaluate("node => node.getBoundingClientRect().top") > flow.get_by_role(
                    "button", name="Resolve request Finished",
                ).evaluate("node => node.getBoundingClientRect().bottom")
                active_arrow = flow.locator(".trace-connector[data-active=true]")
                expect(active_arrow).to_have_count(1)
                expect(active_arrow.locator(".trace-connector-fill")).to_have_css("animation-name", "trace-progress")
                expect(live_planner).to_contain_text("ms est.")
                page.emulate_media(reduced_motion="reduce")
                expect(active_arrow.locator(".trace-connector-fill")).to_have_css("animation-name", "none")
                expect(active_arrow.locator(".trace-connector-fill")).to_be_visible()
                page.emulate_media(reduced_motion="no-preference")
                expect(page.get_by_role("button", name="Clear traces")).to_be_disabled()
                live_url = page.url
                resolve = page.get_by_role("button", name="Resolve request Finished")
                resolve.focus()
                resolve.press("Enter")
                expect(page.get_by_role("heading", name="Resolve request")).to_be_visible()
                follow_live = page.get_by_role("button", name="Follow live")
                follow_live.focus()
                follow_live.press("Enter")
                expect(follow_live).to_be_focused()
                expect(live_planner).to_have_attribute("aria-pressed", "true")
                navigation = page.get_by_role("navigation", name="Workspace")
                navigation.get_by_role("link", name="Source inspector").click()
                expect(page.get_by_role("heading", name="Source inspector")).to_be_visible()
                navigation.get_by_role("link", name="Trace Explorer").click()
                expect(live_planner).to_be_visible()
                assert page.url == live_url and len(question_posts) == 1
                navigation.get_by_role("link", name="Source inspector").click()
                release.set()
                posted = question_posts[0].response()
                assert posted is not None and posted.finished() is None
                navigation.get_by_role("link", name="Trace Explorer").click()
                assert page.url == live_url
                answer = page.get_by_role("region", name="Answer")
                expect(answer.get_by_text("FY2023 reported consolidated revenue", exact=True)).to_be_visible()
                expect(page.get_by_role("button", name="Propose plan Finished")).not_to_contain_text("est.")
                expect(active_arrow).to_have_count(0)
                expect(page.get_by_role("region", name="Trace run")).to_contain_text("total server time")
                with page.expect_popup() as excerpt_info:
                    answer.get_by_role("link").first.click()
                excerpt = excerpt_info.value
                expect(excerpt.locator("body")).to_contain_text("211,915")
                excerpt.close()
                page.get_by_role("button", name="Retrieve evidence Finished").click()
                stage_details = page.get_by_role("region", name="Stage details")
                with page.expect_popup() as stage_info:
                    stage_details.get_by_role("link").first.click()
                stage_excerpt = stage_info.value
                expect(stage_excerpt.locator("body")).to_contain_text("211,915")
                stage_excerpt.close()
                page.set_viewport_size({"width": 375, "height": 800})
                page.emulate_media(reduced_motion="reduce")
                resolve.tap()
                expect(page.get_by_role("heading", name="Resolve request")).to_be_visible()
                run_header = page.get_by_role("region", name="Trace run")
                assert run_header.get_by_role("heading", name=QUESTION).evaluate(
                    "node => node.getBoundingClientRect().bottom",
                ) <= run_header.get_by_role("status").evaluate("node => node.getBoundingClientRect().top")
                assert stage_details.evaluate("node => node.getBoundingClientRect().top") >= flow.evaluate(
                    "node => node.getBoundingClientRect().bottom",
                )
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

                navigation.get_by_role("link", name="Source inspector").click()
                page.locator(".sources").get_by_role("button").click()
                filing = page.get_by_role("region", name="Ask the filing")
                filing_question = filing.get_by_role("textbox")
                filing_question.fill("What was revenue?")
                filing.get_by_role("button", name="Ask").click()
                filing.get_by_role("link", name="View trace").click()
                filing_url = page.url
                expect(page.get_by_role("button", name="Propose plan Skipped")).to_be_visible()
                skip_arrow = flow.locator(".trace-connector[data-status=skipped]").first
                expect(skip_arrow.locator(".trace-connector-fill")).to_have_css("border-inline-start-style", "dashed")
                assert len(question_posts) == 2
                page.reload()
                expect(skip_arrow).to_be_visible()
                expect(page.get_by_role("region", name="Answer")).to_be_visible()
                assert page.url == filing_url and len(question_posts) == 2
                navigation.get_by_role("link", name="Source inspector").click()
                expect(filing_question).to_have_value("What was revenue?")
                expect(filing.get_by_role("link", name="View trace")).to_be_visible()

                collection = page.get_by_role("region", name="Ask the collection")
                collection_question = collection.get_by_role("textbox")
                collection_question.fill(COLLECTION_QUESTION)
                collection.get_by_role("button", name="Search collection").click()
                collection.get_by_role("link", name="View trace").click()
                expect(answer.get_by_text("FY2023 reported consolidated revenue", exact=False)).to_be_visible()
                assert len(question_posts) == 3 and page.url != filing_url
                navigation.get_by_role("link", name="Source inspector").click()
                expect(collection_question).to_have_value(COLLECTION_QUESTION)

                fail_planner.set()
                filing_question.fill(QUESTION)
                filing.get_by_role("button", name="Ask").click()
                filing.get_by_role("link", name="View trace").click()
                expect(page.get_by_role("button", name="Propose plan Failed")).to_be_visible()
                expect(flow.locator(".trace-connector[data-status=failed]")).to_be_visible()
                expect(active_arrow).to_have_count(0)
                expect(answer).to_contain_text("FRAG could not complete the question.")
                expect(page.get_by_text("private planner diagnostic", exact=False)).to_have_count(0)
                fail_planner.clear()

                navigation.get_by_role("link", name="Trace Explorer").click()
                scope.select_option("collection")
                explorer_question.fill(COLLECTION_QUESTION)
                explorer_ask.click()
                expect(answer.get_by_role("link").first).to_be_visible()
                page.get_by_role("button", name="Retrieve evidence Finished").click()
                expect(page.get_by_text("Ranked candidates", exact=True)).to_be_visible()
                expect(page.get_by_role("button", name="Propose plan", exact=False)).to_have_count(0)
                stage_details.locator(".trace-evidence").get_by_role("button").first.click()
                expect(page.get_by_role("button", name="Check evidence Finished")).to_contain_text("Evidence linked")

                page.get_by_role("combobox", name="Retrieval mode", exact=True).select_option("bounded")
                explorer_question.fill("What was Microsoft's reported consolidated revenue growth from FY2021 to FY2023?")
                explorer_ask.click()
                expect(answer).to_be_visible()
                page.get_by_role("button", name="Collapse Recover context").click()
                expect(page.get_by_role("button", name="Search for evidence Finished")).to_have_count(0)
                page.get_by_role("button", name="Expand Recover context").click()
                recovery = flow.get_by_role("button", name="Recover context Finished")
                attempts = recovery.locator("xpath=ancestor::li[1]").locator(":scope > ol")
                expect(attempts.locator(":scope > li > .trace-connector").first).to_be_visible()
                search = attempts.get_by_role("button", name="Search for evidence Finished")
                skipped_calculation = attempts.get_by_role("button", name="Calculate growth Skipped")
                assert search.evaluate("node => node.getBoundingClientRect().bottom") < skipped_calculation.evaluate(
                    "node => node.getBoundingClientRect().top",
                )
                search.click()
                expect(page.get_by_role("heading", name="Search for evidence")).to_be_visible()

                drop_next_stream.set()
                explorer_question.fill(COLLECTION_QUESTION)
                explorer_ask.click()
                expect(page.get_by_text("Connection ended before", exact=False)).to_be_visible()
                expect(page.get_by_role("button", name="Load evidence scope Interrupted")).to_be_visible()
                expect(flow.locator(".trace-connector[data-status=interrupted]")).to_be_visible()
                expect(active_arrow).to_have_count(0)
                interrupted_url = page.url
                page.reload()
                expect(page.get_by_text("Connection ended before", exact=False)).to_be_visible()
                expect(flow.locator(".trace-connector[data-status=interrupted]")).to_be_visible()
                assert page.url == interrupted_url and len(question_posts) == 7

                release.clear()
                scope.select_option("filing")
                explorer_question.fill(QUESTION)
                explorer_ask.click()
                expect(live_planner).to_be_visible()
                page.reload()
                expect(page.get_by_role("button", name="Propose plan Interrupted")).to_be_visible()
                release.set()

                # Lower the trace copy limit to exercise truncation with the retained filing.
                with patch("frag.trace.MAX_OUTCOME_BYTES", 2048):
                    scope.select_option("filing")
                    explorer_question.fill(QUESTION)
                    explorer_ask.click()
                    omissions = answer.get_by_text("Some answer details exceed the trace limit.")
                    expect(omissions).to_be_visible()
                page.reload()
                expect(omissions).to_be_visible()
                expect(answer.get_by_role("link").first).to_be_visible()

                for index in range(10):
                    explorer_question.fill(f"What was revenue? <example {index}>")
                    explorer_ask.click()
                    expect(answer).to_be_visible()
                recent = page.get_by_role("region", name="Recent traces")
                expect(recent.get_by_role("link")).to_have_count(10)
                expect(recent.get_by_role("link", name="What was revenue? <example 9>")).to_be_visible()
                expect(page.locator("example")).to_have_count(0)
                page.goto(filing_url)
                expect(page.get_by_role("heading", name="Trace unavailable")).to_be_visible()
                expect(recent.get_by_role("link")).to_have_count(10)
                recent.get_by_role("button", name="Clear traces").click()
                expect(recent.get_by_text("No recent traces.")).to_be_visible()
                page.reload()
                expect(recent.get_by_text("No recent traces.")).to_be_visible()
                assert len(question_posts) == 19
                browser.close()
        finally:
            release.set()
            release_split.set()
            release_first_stage.set()
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    main()
