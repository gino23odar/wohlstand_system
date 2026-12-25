"""Run from repo root. Use a temporary demo and a loopback-only app server."""
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.request import urlopen

from playwright.sync_api import sync_playwright, expect


def check(page):
    def button(action, value=None):
        extra = '' if value is None else f'[data-val="{value}"]'
        return page.locator(f'button[data-act="{action}"]{extra}').first

    def field(key):
        return page.locator(f'#modalForm [name="{key}"]')

    def submit():
        page.locator('#modalForm [type="submit"]').click()
        expect(page.locator('#dialog')).not_to_be_visible()

    def goto(name):
        page.locator(f'nav button[data-val="{name}"]').click()
        expect(page.locator('#section')).to_have_text(name)

    main = page.locator('#main')
    expect(main).to_contain_text("independent sources")
    goto("Evidence")
    expect(main).to_contain_text("Account C")
    goto("Profile")
    button("life-settings").click()
    field("minutes").fill("45")
    submit()
    expect(main).to_contain_text("45 min maximum")
    goto("Week")
    expect(main).to_contain_text("of 45 min scheduled")
    goto("Finance")
    button("money-add", "balance").click()
    for key, value in {"liquid_pen": "150", "investments_pen": "0",
                       "other_pen": "0", "debt_pen": "20"}.items():
        field(key).fill(value)
    submit()
    expect(main).to_contain_text("S/ 130.00")
    page.set_viewport_size({"width": 390, "height": 860})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.set_viewport_size({"width": 1280, "height": 900})
    goto("Strategy")
    button("studio-compare-new").click()
    for key, value in {"title":"Pilot", "gain":"900", "downside":"0", "cost":"0", "hours":"0.5",
                       "hourly":"30", "chance":"70", "assumption":"Demand", "reconsider":"No renewals"}.items():
        field(key).fill(value)
    submit()
    expect(main).to_contain_text("615.00")
    button("studio-tab", "map").click()
    expect(page.locator("#graph-grid svg path").first).to_be_attached()
    page.locator("#graph-grid button").filter(has_text="Account C").first.click()
    expect(page.locator("#map-info")).to_contain_text("Open source revision")
    button("studio-map-old").click()
    expect(page.locator("#map-rev")).to_be_visible()
    button("studio-tab","news").click()
    button("studio-news-new").click()
    field("title").fill("Local test")
    field("keywords").fill("report")
    submit()
    expect(main).to_contain_text("Local test")
    button("studio-tab", "find").click()
    page.locator('[data-form="studio-find-search"] input[name=text]').fill("report")
    page.get_by_role("button", name="Search evidence").click()
    expect(page.locator("#hits")).to_contain_text("Account C")
    button("studio-tab", "sim").click()
    page.locator('[data-form="studio-sim-run"] button[type=submit]').click()
    expect(page.locator("#simulation")).to_contain_text("beat waiting")
    goto("Week")
    button("override","0").click()
    field("minutes0").fill("0")
    submit()
    expect(button("day","0")).to_contain_text("0 / 0m")
    button("day","1").click()
    button("pin").click()
    field("day").select_option(index=1)
    field("start").fill("18:00")
    submit()
    expect(button("releasePin")).to_be_visible()
    button("releasePin").click()
    expect(button("releasePin")).not_to_be_visible()
    page.locator('[data-done]:enabled').first.check()
    expect(page.locator("main")).to_contain_text("Completed · 1")
    goto("Strategy")
    button("studio-tab","results").click()
    button("studio-results-log").click()
    field("actual").fill("37")
    submit()
    expect(main).to_contain_text("37 actual")
    button("studio-tab", "signals").click()
    button("studio-signals-new").click()
    field("title").fill("Openings")
    field("unit").fill("roles")
    field("threshold").fill("5")
    submit()
    button("studio-signals-value").click()
    field("value").fill("6")
    field("origin").fill("Demo")
    submit()
    expect(main).to_contain_text("Threshold reached")
    button("studio-tab","review").click()
    expect(main).to_contain_text("First review")
    button("studio-review-preview").click()
    expect(page.locator("#dialog")).to_contain_text("Review changes")
    button("close").click()
    button("studio-review-reviewed").click()
    expect(main).to_contain_text("All reviews up to date")
    goto("Roadmap")
    expect(button("studio-tab","review")).not_to_be_visible()
    goto("Strategy")
    page.set_viewport_size({"width": 360, "height": 820})
    for tab in ("compare","map","news","find","sim","results","signals","review"):
        button("studio-tab",tab).click()
        expect(button("studio-tab",tab)).to_have_class("pressed")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), tab


def run():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}/"
    with TemporaryDirectory() as root:
        server = subprocess.Popen([sys.executable, "app.py", "--port", str(port),
                                   "--demo", "--data", root], cwd=Path(__file__).resolve().parents[1])
        try:
            for _ in range(100):
                try:
                    with urlopen(url, timeout=1):
                        break
                except OSError:
                    if server.poll() is not None:
                        raise RuntimeError("Server stopped before startup")
                    time.sleep(.1)
            else:
                raise RuntimeError("Server startup timed out")
            with sync_playwright() as runtime:
                executable = os.getenv("CHROME_BIN")
                browser = runtime.chromium.launch(**({"executable_path": executable} if executable
                                                       else {"channel": "chrome"}))
                page = browser.new_page()
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("response", lambda r: errors.append(str(r.status) + " " + r.url)
                        if r.status >= 400 and "/api/" in r.url else None)
                page.set_default_timeout(6000)
                page.goto(url)
                check(page)
                assert not errors, errors
                browser.close()
                print("Chromium workflows passed")
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    run()
