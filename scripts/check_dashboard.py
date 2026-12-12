"""Optional visual acceptance checks. Requires Playwright and its Chromium shell.

Run `python scripts/check_dashboard.py` from the checkout root after rebuilding.
Run with `--capture` to replace the checked-in screenshot at 1400 × 1010.
"""
import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright


def main(capture, executable=None):
    reports = Path(__file__).resolve().parents[1] / "reports"
    url = (reports / "dashboard.html").as_uri()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=executable)
        page = browser.new_page(viewport={"width": 1400, "height": 1010}, device_scale_factor=1)
        errors = []
        network = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda r: network.append(r.url) if not r.url.startswith("file:") else None)
        page.goto(url)
        assert page.locator("#risk").inner_text() == "2"
        assert page.locator("#short").inner_text() == "3"
        assert page.locator("#exceptions-count").inner_text() == "2"
        row = page.locator("#assemblies tr").filter(has_text="WO-100/1")
        assert "2027-01-22" in row.inner_text()
        if capture:
            page.screenshot(path=reports / "shortage-desk.png")
        page.locator("#site").select_option("SITE-A")
        page.locator("#part").select_option("PART-017")
        assert page.locator("#short").inner_text() == "2"
        assert page.locator("#po").inner_text() == "0.0%"
        page.get_by_role("button", name="Inspect WO-100/1").click()
        assert page.locator("#detail-title").evaluate("el => document.activeElement === el")
        assert "PO-017/1/1 × 2" in page.locator("#components").inner_text()
        assert "2027-01-22" in page.locator("#ledger").inner_text()
        page.get_by_role("button", name="Reset").click()
        page.locator("#site").select_option("SITE-B")
        assert page.locator("#risk").inner_text() == "0"
        page.locator("#action").select_option("Replan")
        assert "No matching demand." in page.locator("#assemblies").inner_text()
        page.get_by_text("Supply exceptions · whole snapshot").click()
        assert "PO-035/1/1" in page.locator("#exceptions").inner_text()
        mobile = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        mobile.goto(url)
        assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        assert not errors, errors
        assert not network, network
        print("Chromium: offline, totals, filters, keyboard focus, PO trace, reset, exceptions and mobile passed.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--capture", action="store_true")
    cli.add_argument("--chromium-executable", type=Path, help="Override the browser installation")
    args = cli.parse_args()
    main(args.capture, args.chromium_executable)
