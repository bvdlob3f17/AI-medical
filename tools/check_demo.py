"""Exercise the public simulation with a clean browser and no user data."""
import argparse
import time
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from itertools import product
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


class Static(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@contextmanager
def serve(url):
    if url:
        yield url.rstrip("/") + "/"
        return
    handler = partial(Static, directory=ROOT / "docs")
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as http:
        Thread(target=http.serve_forever, daemon=True).start()
        try:
            yield "http://127.0.0.1:%s/" % http.server_port
        finally:
            http.shutdown()


def check(browser, url, width, height):
    context = browser.new_context(viewport={"width": width, "height": height})
    page = context.new_page()
    page.set_default_timeout(15000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: errors.append(r.url) if r.method != "GET" or not r.url.startswith(url) else None)
    page.on("response", lambda r: errors.append((r.url, r.status)) if r.status >= 400 else None)
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.goto(url, timeout=45000)
    page.locator(".guide").wait_for()

    def action(name):
        page.locator(f'[data-act="{name}"]').click()

    def until(script):
        deadline = time.monotonic() + 15
        while not page.evaluate(script):
            if time.monotonic() > deadline:
                raise AssertionError((script, page.url, errors))
            page.wait_for_timeout(80)

    def layout():
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        until("Array.from(document.images).every(i => i.complete && i.naturalWidth > 0)")

    layout()
    action("result")
    assert page.locator(".guide h3").inner_text() == "呼吸内科"
    action("undo")
    for a, b in product(["yes", "no", "unknown"], repeat=2):
        for answer in (a, b):
            page.locator(f'[data-pick="{answer}"]').click()
        department = page.locator(".guide h3").inner_text()
        if a == b == "yes":
            assert department == "发热门诊"
        action("summary")
        assert department in page.locator("dialog").inner_text()
        page.keyboard.press("Escape")
        action("undo")
        assert page.locator(".choices button").count() == 3
        action("reset")

    for topic in ("cough", "report", "pressure", "sleep"):
        page.locator("." + topic).click()
        if topic == "cough":
            action("switch")
        page.locator(".media").wait_for()
        if topic == "pressure":
            action("switch")
        layout()
        assert page.locator(".source").first.get_attribute("href").startswith("https://")
        action("enlarge")
        page.locator("dialog img").wait_for()
        page.locator("#close").click()
        action("switch")
        until("document.querySelector('video')?.currentTime > 0")
        layout()

    page.locator("#admin").click()
    for link in ("maas-gallery", "maas-inference", "maas-training", "ops-eval", "ops-security"):
        page.locator(f'.tabs a[href="#{link}"]').click()
        page.locator(f'.dashboard img[src$="{link}.png"]').wait_for()
        layout()
    page.locator("#consult").click()
    page.locator(".guide").wait_for()
    assert page.evaluate("localStorage.length === 0 && sessionStorage.length === 0")
    assert not errors, errors
    print(f"PASS {width}x{height} | 9 triage paths, 4 images, 4 video plays, 5 dashboards, no external requests")
    context.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url")
    args = parser.parse_args()
    with serve(args.url) as origin, sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-proxy-server"])
        for size in ((1366, 850), (390, 844)):
            check(browser, origin, *size)
        browser.close()
