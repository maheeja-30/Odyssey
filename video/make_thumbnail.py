"""Render the YouTube thumbnail (1280x720) from thumbnail.html, using a real position from a live game.

    uv run --no-project --with playwright python video/make_thumbnail.py
"""
import json
import pathlib

from playwright.sync_api import sync_playwright

VID = pathlib.Path(__file__).resolve().parent
frames = json.loads((VID / "out" / "assets" / "game_human.json").read_text(encoding="utf-8"))
board = frames[44]  # a middlegame position from player 1's 108-move draw
out = VID / "out" / "thumbnail.png"
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    page.add_init_script("window.BOARD=" + json.dumps(board) + ";")
    page.goto((VID / "thumbnail.html").as_uri())
    page.wait_for_timeout(500)
    page.screenshot(path=str(out))
    browser.close()
print("wrote", out)
