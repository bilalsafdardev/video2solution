"""Dev-only S6 browser smoke flows. Run with the Playwright dev venv, not the default suite.

    VENV/bin/python tests/browser_smoke.py

Uses a temp library, a stubbed builder, and an ephemeral port. Never touches the
running app on port 8765.
"""
import os
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="v2s-browser-smoke-"))
LIB = TMP / "library"
LIB.mkdir()
os.environ["VS_LIBRARY"] = str(LIB)
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import document_builder as DB  # noqa: E402
import pipeline  # noqa: E402
import server  # noqa: E402
import vslib as V  # noqa: E402

records = TMP / "records.json"
pipeline.RECORDS = records
V.RECORDS = records

GUIDE = ("---\nintent: guide\n---\n# Guide to setup\n\n## Steps\n"
         "- [transcript, line 2] verify the claim\n\n## Sources\n"
         "transcript: line 2 — setup note\n")


def stub_start_job(fields, files=(), slug=None, force=False):
    """Create a real Files-only item locally, with no AI or network call."""
    instruction = str(fields.get("instructions") or fields.get("instruction") or "Make a guide")
    with patch.object(DB, "build_meta",
                      return_value=(GUIDE, {"engine": "stub", "intent": "guide"})), \
         patch.object(DB, "is_complete", return_value=True):
        result = pipeline.process_one(
            "", instruction, "B", "auto", [], "AI agent", "all", False,
            LIB, "sequential")
    slug = result.get("slug")
    if slug:
        item = LIB / slug
        (item / "transcript.md").write_text(
            "line one\nline two: the setup note\nline three\n", encoding="utf-8")
    return {"ok": bool(result.get("ok")), "job": "stub-job", "result": result}


server.start_job = stub_start_job
httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
PORT = httpd.server_address[1]
BASE = f"http://127.0.0.1:{PORT}"
assert PORT != 8765, "smoke must not use the running app's port"

try:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        try:
            page.goto(BASE, wait_until="networkidle")
            assert str(PORT) in page.url, "browser reached a different server"

            # Theme tokens must agree at runtime, not just in the stylesheet source.
            board = page.evaluate(
                "getComputedStyle(document.documentElement)"
                ".getPropertyValue('--color-board').trim()")
            theme = page.locator('meta[name="theme-color"]').get_attribute("content")
            assert board and theme and board.lower() == theme.lower(), (board, theme)
            print("theme tokens: OK")

            # 1. Create a Files-only run with a stub builder.
            page.locator('button[aria-label="Add run to Documents"]').click()
            page.select_option("#workflow", "B")
            page.fill("#instr", "Guide to setup")
            doc = TMP / "source-note.txt"
            doc.write_text("Setup note for the smoke run.\n", encoding="utf-8")
            page.locator("input[type=file]").set_input_files(str(doc))
            page.get_by_role("button", name="Run workflow").click()
            page.wait_for_selector("article[data-slug]", timeout=10000)
            close_intake = page.get_by_role("button", name="Close New run")
            if close_intake.count() and close_intake.is_visible():
                close_intake.click()
            print("Files-only run: OK")

            # 2. Open the reader for that run.
            row = page.locator("article[data-slug] .row-open").first
            row.evaluate("el => el.click()")
            page.wait_for_selector(".reader-head h2", timeout=10000)
            assert page.locator(".reader-head h2").inner_text() not in ("", "Reader")
            print("reader opens: OK")

            # 3. Click a citation and see the cited source line.
            page.wait_for_selector(".cite", timeout=10000)
            page.locator(".cite").first.evaluate("el => el.click()")
            page.wait_for_selector(".leaf .leaf-line", timeout=10000)
            assert "setup note" in page.locator(".leaf").inner_text()
            print("citation opens source: OK")

            # 4. Search with a capital G.
            page.locator(".reader-drawer .drawer-close").evaluate("el => el.click()")
            page.locator("#moreFilters").evaluate("el => el.click()")
            page.locator("#search").fill("Guide")
            page.wait_for_timeout(300)
            assert page.locator("article[data-slug]").count() >= 1
            page.locator("#search").fill("no-such-item")
            page.wait_for_timeout(300)
            assert page.locator("article[data-slug]").count() == 0
            print("capital-G search: OK")
        finally:
            browser.close()
finally:
    httpd.shutdown()
    httpd.server_close()
    print(f"temp library: {LIB}")
