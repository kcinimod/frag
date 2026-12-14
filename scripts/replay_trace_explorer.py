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
                page = browser.new_page(viewport={"width": 1600, "height": 900}, has_touch=True)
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
                saved_filing = page.get_by_label("Saved filing")
                expect(saved_filing.get_by_role("option", name="Microsoft Corporation \u00b7 FY2023", exact=True)).to_be_attached()
                saved_filing.select_option(source["source_id"])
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
                expect(flow.get_by_role("button", name="Fit view", exact=True)).to_be_visible()
                resolve = flow.get_by_role("button", name="Resolve request Finished")
                check = flow.get_by_role("button", name="Check evidence Finished")
                same_row = "([a, b]) => Math.abs(a.getBoundingClientRect().top - b.getBoundingClientRect().top) < 1"
                lower_row = "([a, b]) => a.getBoundingClientRect().top > b.getBoundingClientRect().bottom"
                assert page.evaluate(same_row, [resolve.element_handle(), check.element_handle()])
                stage_details = page.get_by_role("region", name="Stage details")
                expect(stage_details).to_have_count(0)

                page.set_viewport_size({"width": 1100, "height": 900})
                planner_handle, check_handle = live_planner.element_handle(), check.element_handle()
                page.wait_for_function(same_row, arg=[check_handle, planner_handle])
                page.wait_for_function("([a,b]) => a.getBoundingClientRect().left < b.getBoundingClientRect().left",
                                       arg=[planner_handle, check_handle])
                page.set_viewport_size({"width": 1400, "height": 900})
                page.wait_for_function(lower_row, arg=[planner_handle, check_handle])
                active_edge = flow.locator(".trace-connector[data-active=true]")
                active_dashes = active_edge.locator(".trace-dashes")
                expect(active_edge).to_have_count(1)
                expect(active_dashes).to_have_css("animation-name", "trace-progress")
                expect(active_dashes).to_have_css("marker-end", "none")
                expect(active_dashes).not_to_have_attribute("pathLength", "100")
                expect(active_dashes).to_have_css("stroke-dasharray", "7px, 6px")
                page.wait_for_function("path => Math.abs(path.getTotalLength() - 130) < 13",
                                       arg=active_dashes.element_handle())

                viewport = flow.locator(".react-flow__viewport")
                before_zoom = viewport.evaluate("node => getComputedStyle(node).transform")
                flow.get_by_role("button", name="Zoom out").click()
                page.wait_for_function("([node, before]) => getComputedStyle(node).transform !== before",
                                       arg=[viewport.element_handle(), before_zoom])
                assert page.evaluate(lower_row, [planner_handle, check_handle])
                expect(live_planner).to_contain_text("ms est.")
                page.emulate_media(reduced_motion="reduce")
                expect(active_dashes).to_have_css("animation-name", "none")
                expect(active_dashes).to_have_css("visibility", "visible")
                page.emulate_media(reduced_motion="no-preference")
                expect(page.get_by_role("button", name="Clear traces")).to_be_disabled()
                live_url = page.url
                resolve.focus()
                resolve.press("Enter")
                expect(page.get_by_role("heading", name="Resolve request")).to_be_visible()
                page.keyboard.press("Escape")
                expect(stage_details).to_have_count(0)
                expect(resolve).to_be_focused()
                resolve.press("Enter")
                follow_live = page.get_by_role("button", name="Follow live")
                follow_live.focus()
                follow_live.press("Enter")
                expect(follow_live).to_be_focused()
                expect(live_planner).to_have_attribute("aria-pressed", "true")
                expect(stage_details.get_by_role("heading", name="Propose plan")).to_be_visible()
                stage_details.get_by_role("button", name="Close stage details").click()
                expect(live_planner).to_be_focused()
                before_zoom = viewport.evaluate("node => getComputedStyle(node).transform")
                flow.get_by_role("button", name="Zoom out").click()
                page.wait_for_function("([node, before]) => getComputedStyle(node).transform !== before",
                                       arg=[viewport.element_handle(), before_zoom])
                manual_viewport = viewport.evaluate("node => getComputedStyle(node).transform")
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
                actual_viewport = viewport.evaluate("node => getComputedStyle(node).transform")
                assert actual_viewport == manual_viewport, (manual_viewport, actual_viewport)
                expect(page.get_by_role("button", name="Propose plan Finished")).not_to_contain_text("est.")
                expect(active_edge).to_have_count(0)
                expect(stage_details).to_have_count(0)
                expect(page.get_by_role("region", name="Trace run")).to_contain_text("total server time")
                with page.expect_popup() as excerpt_info:
                    answer.get_by_role("link").first.click()
                excerpt = excerpt_info.value
                expect(excerpt.locator("body")).to_contain_text("211,915")
                excerpt.close()
                retrieve = flow.get_by_role("button", name="Retrieve evidence Finished")
                retrieve.hover()
                expect(stage_details.get_by_role("heading", name="Retrieve evidence")).to_be_visible()
                popup_in_viewport = """details => {
                    const box = details.getBoundingClientRect();
                    return box.left >= 0 && box.top >= 0 && box.right <= innerWidth && box.bottom <= innerHeight;
                }"""
                page.wait_for_function(popup_in_viewport, arg=stage_details.element_handle())
                stage_details.get_by_role("heading", name="Retrieve evidence").hover()
                with page.expect_popup() as hovered_excerpt:
                    stage_details.get_by_role("link").first.click()
                expect(hovered_excerpt.value.locator("body")).to_contain_text("211,915")
                hovered_excerpt.value.close()
                page.keyboard.press("Escape")
                expect(stage_details).to_have_count(0)
                retrieve.hover()
                expect(stage_details).to_be_visible()
                page.mouse.move(0, 0)
                expect(stage_details).to_have_count(0)
                retrieve.click()
                page.mouse.move(0, 0)
                stage_details.get_by_role("button", name="Next stage").click()
                expect(stage_details.get_by_role("heading", name="Check evidence")).to_be_visible()
                stage_details.get_by_role("button", name="Previous stage").click()
                expect(stage_details.get_by_role("heading", name="Retrieve evidence")).to_be_visible()
                with page.expect_popup() as stage_info:
                    stage_details.get_by_role("link").first.click()
                stage_excerpt = stage_info.value
                expect(stage_excerpt.locator("body")).to_contain_text("211,915")
                stage_excerpt.close()
                stage_details.get_by_role("button", name="Close stage details").click()
                page.set_viewport_size({"width": 390, "height": 800})
                page.emulate_media(reduced_motion="reduce")
                load_scope = flow.get_by_role("button", name="Load evidence scope Finished")
                page.wait_for_function(lower_row, arg=[resolve.element_handle(), load_scope.element_handle()])
                flow.get_by_role("button", name="Fit view", exact=True).click()
                check.tap()
                expect(page.get_by_role("heading", name="Check evidence")).to_be_visible()
                run_header = page.get_by_role("region", name="Trace run")
                assert run_header.get_by_role("heading", name=QUESTION).evaluate(
                    "node => node.getBoundingClientRect().bottom",
                ) <= run_header.get_by_role("status").evaluate("node => node.getBoundingClientRect().top")
                page.wait_for_function(popup_in_viewport, arg=stage_details.element_handle())
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                stage_details.get_by_role("button", name="Close stage details").click()
                page.set_viewport_size({"width": 1200, "height": 900})

                navigation.get_by_role("link", name="Source inspector").click()
                page.locator(".sources").get_by_role("button").click()
                filing = page.get_by_role("region", name="Ask the filing")
                filing_question = filing.get_by_role("textbox")
                filing_question.fill("What was revenue?")
                filing.get_by_role("button", name="Ask").click()
                filing.get_by_role("link", name="View trace").click()
                filing_url = page.url
                expect(page.get_by_role("button", name="Propose plan Skipped")).to_be_visible()
                skip_edge = flow.locator(".trace-connector[data-status=skipped]").first
                expect(skip_edge.locator(".trace-dashes")).to_have_css("stroke-dasharray", "3px, 7px")
                assert len(question_posts) == 2
                page.reload()
                expect(skip_edge).to_have_count(1)
                assert skip_edge.locator(".trace-dashes").evaluate("path => path.getTotalLength() > 0")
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
                expect(flow.locator(".trace-connector[data-status=failed] .trace-dashes")).to_have_count(1)
                expect(active_edge).to_have_count(0)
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
                flow.get_by_role("button", name="Fit view", exact=True).click()
                page.get_by_role("button", name="Collapse Recover context").click()
                expect(page.get_by_role("button", name="Search for evidence Finished")).to_have_count(0)
                page.get_by_role("button", name="Expand Recover context").click()
                search = flow.get_by_role("button", name="Search for evidence Finished")
                skipped_calculation = flow.get_by_role("button", name="Calculate growth Skipped")
                assert page.evaluate("([a,b]) => !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING)",
                                     [search.element_handle(), skipped_calculation.element_handle()])
                outer_recovery_group = flow.locator(".trace-recovery-group").first
                assert page.evaluate("([group, node]) => group.getBoundingClientRect().right > "
                                     "node.getBoundingClientRect().right",
                                     [outer_recovery_group.element_handle(), skipped_calculation.element_handle()])
                flow.get_by_role("button", name="Fit view", exact=True).click()
                search.click()
                expect(page.get_by_role("heading", name="Search for evidence")).to_be_visible()

                drop_next_stream.set()
                explorer_question.fill(COLLECTION_QUESTION)
                explorer_ask.click()
                expect(page.get_by_text("Connection ended before", exact=False)).to_be_visible()
                expect(page.get_by_role("button", name="Load evidence scope Interrupted")).to_be_visible()
                expect(flow.locator(".trace-connector[data-status=interrupted] .trace-dashes")).to_have_count(1)
                expect(active_edge).to_have_count(0)
                interrupted_url = page.url
                page.reload()
                expect(page.get_by_text("Connection ended before", exact=False)).to_be_visible()
                expect(flow.locator(".trace-connector[data-status=interrupted] .trace-dashes")).to_have_count(1)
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
