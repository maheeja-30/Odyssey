"""Capture the real pages the video shows (public Lichess pages, no login) with Edge at 1920x1080."""
import pathlib
import sys

from playwright.sync_api import sync_playwright

OUT = pathlib.Path(__file__).resolve().parent / "out" / "assets"
OUT.mkdir(parents=True, exist_ok=True)

PAGES = {
    "lichess-profile.png": "https://lichess.org/@/OdysseyBot",
    # A real bot-vs-bot game from the live layer (OdysseyBot, adaptive, vs plumbot).
    "lichess-bot-game.png": "https://lichess.org/" + (sys.argv[1] if len(sys.argv) > 1 else "kRllRRaO"),
}

with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
    for name, url in PAGES.items():
        page.goto(url, wait_until="load", timeout=60000)
        page.wait_for_timeout(4000)
        page.screenshot(path=str(OUT / name))
        print("saved", name, "from", url)
    browser.close()

